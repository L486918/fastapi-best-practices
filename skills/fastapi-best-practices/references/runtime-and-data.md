# 运行时、数据访问与迁移

## 目录

- [选择同步或异步调用链](#选择同步或异步调用链)
- [组织应用生命周期](#组织应用生命周期)
- [管理依赖、流式响应和后台任务](#管理依赖流式响应和后台任务)
- [确定 Session 与事务所有者](#确定-session-与事务所有者)
- [处理并发和数据约束](#处理并发和数据约束)
- [控制查询和序列化成本](#控制查询和序列化成本)
- [审查与部署数据库迁移](#审查与部署数据库迁移)
- [实施前核验](#实施前核验)

按项目实际依赖版本查阅链接中的对应文档；这些规则不要求所有项目采用同一个 ORM、数据库或并发模型。
采用 SQLAlchemy 时，以下模式以 2.x 风格为基础；改造旧项目先确认现有会话和提交约定。

## 选择同步或异步调用链

先列出一个用例真正调用的数据库驱动、HTTP SDK、文件操作和计算任务，再选执行方式。

| 调用链 | 实施方式 |
|---|---|
| 原生异步数据库／HTTP I/O | 使用 `async def`，等待相应异步方法 |
| 主要使用阻塞 SDK 或同步数据库 | 使用同步路由／依赖，或将完整阻塞操作放入明确的线程边界 |
| 异步用例中偶发阻塞 I/O | 对这一操作显式卸载；限制并发并处理取消与超时 |
| 大量 CPU 计算 | 按需求采用进程或作业系统；不要仅把函数改成 `async def` |
| 无 I/O 的轻量转换 | 保持普通纯函数；由调用者直接调用 |

FastAPI 自动在线程池调用它管理的同步路由和依赖；普通 helper 不因被异步路由调用而获得这种行为。
因此禁止在异步请求路径直接执行 `requests.get()`、阻塞数据库查询或 `time.sleep()`。
参阅 [FastAPI 并发说明](https://fastapi.tiangolo.com/async/)。

- 使用线程卸载时，把阻塞资源的创建、使用和释放安排在适合该驱动的边界内。
- 不跨线程并发操作同一个 Session；不要把数据库连接随意交给另一条线程。
- 为批量并发设置容量限制；任务数、连接池大小和上游配额必须相容。
- 将请求取消视为正常控制流，使用上下文管理器释放资源，不吞掉取消异常。
- 不默认扩大线程池；先定位阻塞、队列等待与连接池瓶颈，再测量调整效果。
- 线程池也服务同步依赖等操作，不能把全部容量预算当作某一个端点专有。

参阅 [Starlette 线程池](https://www.starlette.io/threadpool/)；具体默认值随部署版本核验。

## 组织应用生命周期

让 `create_app()` 组装配置、路由、异常处理和依赖；让 `lifespan` 管理需要启动与关闭的共享资源。
在导入阶段只定义对象与纯配置结构，避免连接数据库、访问网络、执行迁移或装载大型模型。
区分应用实例／worker 级资源与请求级资源，不把 Session 存在全局变量或 `app.state` 中共享。

- 在 lifespan 建立和关闭 HTTP 客户端、数据库 engine／连接池，以及确有需要的缓存连接。
- 为多个资源采用上下文管理器或 `AsyncExitStack`；即使后续初始化失败，也释放已获取的资源。
- 对 async engine 在关闭时等待 `dispose()`；不依赖垃圾回收释放异步连接。
- 为每个 worker 分别计算资源额度：进程数会放大连接池、内存和上游连接总量。
- 不在每个 worker 的启动钩子自动执行生产迁移；部署步骤应有单独的迁移所有者。
- 配置 lifespan 后不要再期待旧 `startup`／`shutdown` 事件同时运行。

参阅 [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/) 和 [SQLAlchemy asyncio](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)。

### 共享 HTTP 客户端示例

前置条件：项目已安装兼容的 FastAPI 与 HTTPX；上游地址来自已校验配置。
以下只展示资源组装和取用，不包含路由、鉴权、重试策略或完整项目；数字是待按负载调整的示例值。

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

import httpx
from fastapi import FastAPI, Request


def create_app(upstream_url: str) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(
            base_url=upstream_url,
            timeout=httpx.Timeout(5.0, connect=2.0, pool=1.0),
            limits=httpx.Limits(max_connections=30, max_keepalive_connections=10),
        ) as client:
            app.state.upstream_http = client
            yield

    return FastAPI(lifespan=lifespan)


async def get_upstream_http(request: Request) -> httpx.AsyncClient:
    return cast(httpx.AsyncClient, request.app.state.upstream_http)
```

在集成适配器内调用客户端，处理上游状态码和协议错误，向用例返回项目自己的结果或异常。
不要在共享客户端上修改某个用户专属的默认认证信息；逐次请求传入，避免跨请求泄漏。
避免在每个请求或热循环中反复创建客户端，以保留连接池收益。
参阅 [HTTPX async 客户端](https://www.python-httpx.org/async/)。

- 明确 connect、read、write、pool timeout；read timeout 限制等待数据块的时间，不等于请求总时限。
- 若有总时限要求，另外设置整个操作的 deadline，并为重试共享这个预算。
- 仅对适合重试的瞬时错误和幂等操作进行有限重试；写入先考虑幂等键。
- 保留上游错误分类、耗时和请求关联标识；避免在日志中记录认证头或敏感响应。
- 保持 TLS 校验；不要为解决连接错误默认设置 `verify=False`。

参阅 [HTTPX 超时语义](https://www.python-httpx.org/advanced/timeouts/)。

## 管理依赖、流式响应和后台任务

依赖负责组装请求资源和边界检查；可复用业务用例用普通参数接收资源，不依赖 FastAPI 来解析内部调用。
理解 `Depends` 的默认复用是请求内缓存，不是跨请求缓存或永久单例。
参阅 [FastAPI 子依赖与缓存](https://fastapi.tiangolo.com/tutorial/dependencies/sub-dependencies/)。

- Session 依赖默认只负责创建与关闭；不要在默认 `yield` 后放决定请求成功的 `commit()`。
- 写入必须在成功响应开始发送前完成；提交错误需有机会转换为适当错误响应。
- 使用 `try/finally` 或上下文管理器关闭资源；捕获异常后重新抛出或明确转换，不静默吞掉。
- 选择清理时机时区分“路由函数结束”与“响应全部发送结束”。
- 当前文档中 `yield` 默认 `scope="request"` 在响应发送后退出；`scope="function"` 在发送前退出。
- `scope="function"` 自 FastAPI 0.121.0 提供；使用前核验版本以及子依赖的 scope 兼容关系。
- 将 streaming、依赖异常和清理时机纳入涉及这些行为的升级验证。

参阅 [yield 依赖](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/) 和 [版本行为说明](https://fastapi.tiangolo.com/advanced/advanced-dependencies/)。

流式读取需要资源存活到消费完毕；不要在函数级清理后继续通过生成器读取同一个 Session。
若数据已可物化为有界结果，先结束数据库事务再慢速发送；大结果则为流单独设计连接占用、取消和清理。
流式响应开始后不能再承诺把后续错误改为另一个 HTTP 状态码，应设计流内错误与观察方式。

后台任务仅接收 ID、已验证的标量或可序列化数据；在任务内创建自己的 Session 和其他短生命周期资源。
提交后再触发依赖新数据的任务；若必须可靠地协调数据库变更与消息发布，按需求采用事务 outbox。
区分可丢失的轻量同进程工作和需要持久化、重试、跨进程处理的作业，不把 `BackgroundTasks` 当成持久队列。
参阅 [FastAPI 后台任务](https://fastapi.tiangolo.com/tutorial/background-tasks/)。

## 确定 Session 与事务所有者

先写清“谁创建 Session、谁开启事务、谁提交、谁回滚”，再实现写入用例。
让应用用例／工作单元拥有提交决策；repository 负责查询、写入和必要的 flush，不在每个方法内 commit。
多个 repository 参与一个业务操作时共享同一顺序执行的事务，避免部分成功。

SQLAlchemy 的查询、`add()` 等操作可触发 autobegin；已开启事务的 Session 再进入外层 `begin()` 会报错。
认证依赖查询过同一 Session 后，再在 service 中无条件 `async with session.begin()` 是常见错误。
参阅 [Session basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html) 和 [Session.begin](https://docs.sqlalchemy.org/en/20/orm/session_api.html#sqlalchemy.orm.Session.begin)。

选择并贯彻一个明确模式：

1. **显式事务上下文**：由用例获取新 Session，在第一次数据库操作前 `begin()`；上下文负责提交或回滚。
2. **autobegin 与显式提交**：允许前置读取已经开启事务；由指定用例统一 commit，失败时 rollback，不再无条件 begin。

不要用 `if session.in_transaction()` 随意略过所有权判断，也不要为了避免报错提前 commit／rollback 其他层的事务。
不要把 savepoint 当成掩盖错误边界的方法；只有业务确实允许局部失败时才使用嵌套事务。
发生 flush 错误后，继续使用 Session 前必须 rollback；或者关闭并丢弃该 Session。

### 显式事务示例

前置条件：factory 为 `async_sessionmaker[AsyncSession]`；repository 不提交；输入、输出模型及仓储由项目定义。
factory 产生一个尚未执行数据库操作的新 Session；所有响应所需属性都必须已加载。
以下仅展示写入编排；需要与写入一致的对象权限／库存判断也放在这个事务内。

```python
async def create_order(factory, payload):
    async with factory() as session:
        async with session.begin():
            order = await order_repository.insert(session, payload)
            await session.flush()
            response = OrderRead.model_validate(order)
        # 正常退出 begin 后才返回；这里不再访问数据库或懒加载属性。
        return response
```

在真实项目补齐类型注解，并将期望的约束冲突转换成领域异常；不要把所有数据库错误都伪装成重复数据。
需要生成字段时在事务内 flush／显式 refresh，完成响应 DTO 后再提交，避免提交后序列化触发新查询。
不要将“commit 后的新查询失败”描述为前面写入已回滚；已成功提交的事务无法被后续 rollback 撤销。
提交时连接中断可能使结果不确定；通过幂等键或业务状态核对恢复，不盲目重复写入。
避免在持有数据库锁时等待慢速 HTTP 调用；跨系统操作先明确一致性与补偿需求。

## 处理并发和数据约束

AsyncSession 是有状态事务对象；每个并发 task 使用自己的实例。
不要对共享 Session 调用 `asyncio.gather()`；同一事务内顺序 await，独立事务才分配独立 Session。
参阅 [SQLAlchemy asyncio 并发要求](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#using-asyncsession-with-concurrent-tasks)。

- 将唯一性、非空、外键和关键检查约束落实到数据库；应用预查只改善提示，不能阻止并发竞争。
- 为约束命名，按具体约束／驱动错误分类映射冲突；保留原始异常链供内部排查。
- 更新库存、余额、配额时选择原子条件更新、版本号或必要的行锁，并检查影响行数。
- 对锁顺序、隔离级别、死锁重试进行业务判断；不要默认给所有查询加锁。
- 重试完整的可重试事务边界，限制次数；事务中的外部副作用也必须可安全重试。
- 多租户查询把 tenant／owner 条件作为明确范围；修改和删除同样验证对象授权。
- 幂等记录应由数据库唯一约束仲裁，并校验同一键的请求语义，不能仅依赖进程内字典。

参阅 [SQLAlchemy 约束](https://docs.sqlalchemy.org/en/20/core/constraints.html) 与 [事务管理](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html)。

## 控制查询和序列化成本

按响应所需字段和访问路径设计查询；Pydantic 负责数据边界，数据库负责集合过滤、排序、聚合和约束。
不要为了避免 Python 代码，把所有业务规则或所有响应 JSON 拼装都下推到 SQL。

- 明确加载响应需要的关联；列表接口优先检查 N+1，按场景选择 `selectinload`、join 或专门投影。
- async ORM 避免属性访问隐式触发 I/O；在 Session 有效期间完成所需加载与 DTO 转换。
- `expire_on_commit=False` 可减少提交后属性过期问题，但不能加载原本未加载的关系。
- 设置分页上限、可排序字段白名单和稳定排序；排序字段不唯一时追加唯一键。
- 大量或变化频繁的数据按需要采用游标分页；游标包含排序位置且与筛选条件保持一致。
- 不假设每个列表都需要昂贵的总数统计；契约允许时单独提供或省略。
- 索引跟随查询与约束设计，用目标数据库执行计划验证，不给每个字段机械加索引。
- 对资金使用明确精度和舍入规则，对时间使用明确时区语义；确认数据库与响应编码一致。

参阅 [异步隐式 I/O](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#preventing-implicit-io-when-using-asyncsession) 和 [关联加载](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html)。

## 审查与部署数据库迁移

为迁移使用真实应用的 metadata，确保所有需要的模型已注册，并采用一致的约束命名规则。
将 autogenerate 的输出视为候选补丁：逐项审查类型、默认值、空值、索引、外键与数据影响。
表／列重命名可能被推断成删除再新增；手工修正，不执行会意外丢数据的候选迁移。
参阅 [Alembic autogenerate 限制](https://alembic.sqlalchemy.org/en/latest/autogenerate.html)。

- 验证空库升级到目标版本，并验证有代表性旧数据的升级路径；不要只验证 ORM 建表。
- 在部署任务中运行迁移，明确单一执行者、失败处理和数据库目标，不由所有 web worker 竞争执行。
- 对大表评估锁时间、表重写、索引建立和事务时长，采用目标数据库支持的方式。
- 数据回填分批、可恢复且可观测；避免在大型单次迁移事务里执行长时间全表业务处理。
- 已经共享或执行过的迁移通过新 revision 修正；不要修改历史来隐藏线上差异。
- 审查多分支产生的 heads，确认依赖顺序后合并，不把迁移冲突当作普通文本冲突解决。

需要新旧应用共存时使用 expand-contract：先增加兼容结构，再部署可兼容代码，随后回填与验证，最后单独移除旧结构。
每一步声明可读写版本、数据不变量和恢复方式；不要在同次滚动部署中立即删除旧代码仍使用的列。
破坏性变更明确备份／恢复或前向修复方案；不伪造一个无法恢复数据的 downgrade。
`alembic check` 可辅助发现未生成的 schema 差异，但不能代替迁移审查与真实升级验证。

## 实施前核验

核对 Python、FastAPI、Starlette、Pydantic、SQLAlchemy、Alembic、数据库驱动与 HTTPX 的实际兼容范围。
重点确认 yield scope、事务 API、驱动 savepoint／锁行为和迁移功能；不要把当前文档的新 API 直接写进旧项目。
记录采用的事务模式、资源生命周期和迁移部署命令，让接手者能判断一次变更应改哪一层。
