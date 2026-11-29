# 测试、交付与维护

## 目录

- [按变更风险选择测试](#按变更风险选择测试)
- [建立正确的测试生命周期](#建立正确的测试生命周期)
- [隔离数据库与外部系统](#隔离数据库与外部系统)
- [选择有意义的行为断言](#选择有意义的行为断言)
- [让依赖与 CI 可复现](#让依赖与-ci-可复现)
- [检查生产运行条件](#检查生产运行条件)
- [渐进重构与升级](#渐进重构与升级)
- [交付说明与完成标准](#交付说明与完成标准)

根据项目规模、部署条件和本次改动选择下列步骤，不为简单应用强制安装一整套平台。
测试应说明重要行为为何可靠；不要为了覆盖率或检查项数量，复制实现或测试无意义常量。

## 按变更风险选择测试

先确认受影响的业务规则、接口契约、资源生命周期、数据不变量和外部依赖，再选择最低充分的验证层级。

| 风险或改动 | 首选验证 | 需要证明什么 |
|---|---|---|
| 纯计算、状态转换、规则组合 | 单元测试 | 边界输入和业务不变量，使用普通参数即可运行 |
| 参数、响应、异常、依赖接线 | API 测试 | 真实路由解析、状态码、响应 schema 与边界错误 |
| SQL、约束、事务、驱动行为 | 数据库集成测试 | 与生产方言相符的真实行为 |
| 外部 HTTP 适配器 | 协议契约测试 | 请求构造、响应解析、错误和超时映射 |
| 对外接口或客户端生成变化 | 契约比较与关键消费方测试 | 输入／输出兼容、OpenAPI 的实际影响 |
| schema 或数据迁移 | 迁移测试 | 空库和有旧数据的升级路径、关键数据保留 |
| 生命周期、连接池、并发故障 | 专项集成或小规模负载验证 | 正确释放、边界容量和可复现的故障行为 |

小型纯读取改动不必同时增加所有层级；高风险写入不能仅靠 mock repository 的测试宣称数据库正确。
回归测试先复现修复目标，再断言外部可见行为；实现细节重构时尽量保持测试稳定。
对一次已定位的问题运行相关测试；只有仍存在具体风险或项目有明确门禁时才扩大范围。

## 建立正确的测试生命周期

优先通过 `create_app(test_settings)` 构造独立应用；测试配置必须指向隔离资源。
不要在导入测试模块时建立异步连接池，也不要让普通单元测试因导入应用而访问外部服务。
使用实际的依赖函数对象作为 `dependency_overrides` 键，在请求前设置，在 teardown 中恢复。
独立应用可清空 overrides；共享应用则恢复原字典，不破坏其他 fixture 预先设置的内容。
参阅 [FastAPI 测试依赖覆盖](https://fastapi.tiangolo.com/advanced/testing-dependencies/)。

### 同步客户端

`TestClient` 必须进入上下文才能运行应用 lifespan；只创建实例不满足该条件。
安装测试依赖前核验当前 [Starlette TestClient 文档](https://starlette.dev/testclient/) 要求的客户端库；不要把 `httpx` 与 `httpx2` 的依赖、导入或异常类型混用，也不要用忽略全部弃用告警代替兼容性处理。
前置条件：项目提供 `myapp.main.create_app` 和隔离的 `test_settings` fixture；按真实包名修改导入。
此片段可放在 `conftest.py`，仅展示客户端生命周期，不构成完整测试套件。

```python
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from myapp.main import create_app


@pytest.fixture
def client(test_settings) -> Iterator[TestClient]:
    app = create_app(test_settings)
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
```

参阅 [FastAPI 生命周期测试](https://fastapi.tiangolo.com/advanced/testing-events/)。
需要直接 await 数据库并与应用共享异步资源时，选择下一种方式，避免跨事件循环复用资源。

### 异步客户端

HTTPX 的 `ASGITransport` 不自行启动 lifespan；显式组合 `LifespanManager` 与 `AsyncClient`。
前置条件：已安装测试用 pytest、AnyIO、HTTPX、asgi-lifespan；应用及测试配置契约同上。
下例明确针对 `httpx` API；采用 `httpx2` 时依据相应版本文档调整并验证，不能只替换包名后宣称兼容。TestClient 的依赖变化不等于应用的出站 HTTP 客户端必须一并更换。
以下选用 asyncio 后端；测试函数使用 `@pytest.mark.anyio`，客户端、应用和数据库 fixture 保持一致的生命周期。

```python
from collections.abc import AsyncIterator

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from myapp.main import create_app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def async_client(test_settings, anyio_backend) -> AsyncIterator[AsyncClient]:
    app = create_app(test_settings)
    try:
        async with LifespanManager(app) as manager:
            transport = ASGITransport(app=manager.app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                yield client
    finally:
        app.dependency_overrides.clear()
```

使用 `manager.app` 保留 lifespan state；在应用 lifespan 内创建和关闭异步资源。
需要设置 overrides 时在进入管理器前配置应用，或拆出独立的 app fixture，保持同样的清理责任。
默认采用函数级资源；扩大 fixture scope 前，同时调整后端 fixture 和数据库资源的作用域。
不要让 session／module 级连接池跨越多个已关闭的事件循环。
不要同时开启 AnyIO 与 pytest-asyncio 的自动接管模式；选择一套项目内一致的配置。
参阅 [HTTPX ASGI transport](https://www.python-httpx.org/advanced/transports/)、[asgi-lifespan](https://github.com/florimondmanca/asgi-lifespan) 与 [AnyIO 测试](https://anyio.readthedocs.io/en/stable/testing.html)。

## 隔离数据库与外部系统

根据测试目标选择独立数据库、独立 schema、重建／清理数据或外部事务；测试结束后验证无跨测试污染。
并行测试为每个 worker 分配隔离命名空间，避免共享固定主键、端口和同一可写 schema。
禁止测试自动使用生产连接信息；破坏性清理脚本必须验证目标属于测试环境。

- PostgreSQL 的专属类型、约束、锁、排序和事务语义，用 PostgreSQL 集成环境验证。
- SQLite 适合其本身或不依赖数据库方言的轻量场景，不能证明 PostgreSQL 行为正确。
- 通过真实迁移建立至少一条集成验证路径；仅 `metadata.create_all()` 无法验证迁移文件。
- SQLAlchemy 可将 Session 绑定外部事务并使用 `join_transaction_mode="create_savepoint"` 做测试隔离。
- 采用该模式前核验驱动／数据库 SAVEPOINT 支持，并确保所有受测写入使用同一个预期连接边界。
- 外围回滚不代表验证过真正的顶层 commit；延迟约束、提交失败等需要单独的真实提交测试。
- 不用 savepoint 包装或 mock commit 把实际事务错误隐藏成绿色结果。

参阅 [SQLAlchemy 测试事务模式](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html#joining-a-session-into-an-external-transaction-such-as-for-test-suites) 与 [savepoint 限制](https://docs.sqlalchemy.org/en/20/orm/session_api.html#sqlalchemy.orm.Session.params.join_transaction_mode)。

对外部 HTTP，在客户端／transport 边界替换网络，验证适配器发送的实际方法、路径、请求头和正文。
保留真实 schema 校验与错误映射，避免从路由到 repository 全部替换而失去集成信号。
按需要验证超时、断连、限流、异常正文和重试耗尽；常规测试不依赖不受控制的公网服务。
后台任务和时间相关行为使用明确可等待的完成条件、可注入时钟或受控队列，避免靠长时间 sleep 猜测。

## 选择有意义的行为断言

按业务实际选择以下场景，不把不存在的功能变成必须实现的测试任务。

- **鉴权与授权**：未登录、无权限、资源归属错误；需要多租户时覆盖跨租户读取、修改和删除。
- **写入与约束**：成功后数据库结果正确；失败后不留下半完成状态；并发唯一冲突有确定行为。
- **事务**：回滚、提交失败、响应前错误映射；另行处理连接中断造成的提交结果不确定。
- **PATCH**：未提供字段与显式 `null` 区分，服务端管理字段不可被客户端覆盖。
- **分页**：大小上限、稳定排序、相同排序值、游标边界和筛选条件，避免漏项与重复项。
- **接口契约**：状态码、必填／可空、输入输出字段、错误格式和敏感字段不泄漏。
- **外部依赖**：成功、异常、超时，以及重试是否会重复副作用。
- **生命周期**：启动、关闭、初始化失败后的释放；涉及流式响应时覆盖取消与清理。

不要只断言状态码；对关键写入同时核对持久化结果与错误时的副作用。
需要检查 500 响应正文时，明确配置客户端不重新抛出应用异常；其他测试保留默认抛出以暴露缺陷。
覆盖率用于发现遗漏，再决定是否补测试；不设置没有业务依据的统一 100% 目标。

## 让依赖与 CI 可复现

先读取真实 `pyproject.toml`、锁文件、包布局和现有 CI，再选择命令；不要生成引用不存在目录或依赖组的流水线。
只维护一套项目依赖事实来源；应用保存经过解析器真实生成的锁文件，不手写包版本、哈希或伪造锁结果。
无法联网解析依赖时明确阻塞点，保留清晰配置，不声称锁文件已验证。

使用 uv 时，`--locked` 会在锁文件与项目元数据不一致时报错；`--frozen` 跳过这种一致性检查。
因此 CI 检查用 `uv lock --check` 或带 `--locked` 的命令，不把 `--frozen` 描述为锁文件同步性验证。
构建缓存层若有理由使用 frozen，仍在完整元数据可用的步骤执行一致性检查。
参阅 [uv 锁定与同步](https://docs.astral.sh/uv/concepts/projects/sync/)。

选择 Ruff 做格式和 lint，再选择 **一种** 类型检查器，如 mypy 或 Pyright，避免默认堆叠重复工具。
规则、Python 目标版本和目录配置写入项目实际配置；不要用全局忽略消除新增错误。
旧项目允许有范围清楚的渐进基线，新增代码遵循目标规则；明确遗留项而不一口气重写全库。

以下命令仅适用于已定义 `dev` 依赖组、`src/` 包布局和 mypy 的 uv 项目；按现有工具链调整：

```bash
uv sync --locked --group dev
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src
uv run --locked pytest -q
```

确认 CI、README 和本地入口运行的是同一组命令；明确所需数据库服务和环境变量。
Ruff 配置参阅 [官方配置说明](https://docs.astral.sh/ruff/configuration/)，mypy 配置参阅 [官方配置说明](https://mypy.readthedocs.io/en/stable/config_file.html)。
让 FastAPI 约束兼容的 Starlette 范围，再由锁文件固定解析结果；不要随意单独升级／强制 pin 不兼容的 Starlette。
参阅 [FastAPI 版本与升级](https://fastapi.tiangolo.com/deployment/versions/)。

## 检查生产运行条件

- 使用明确的生产启动入口，禁用开发用 `--reload`，验证启动与优雅关闭。
- 按部署环境配置 HTTPS／可信代理；不要把所有来源的代理头默认当作可信。
- 用环境配置和秘密管理机制提供凭证，示例文件只放示例值，不把本地 `.env` 打包进镜像。
- 在部署流程中由单一执行者进行数据库迁移；明确迁移失败时是否允许应用继续部署。
- 按 worker、实例和并发任务总数计算数据库／HTTP 连接预算，为后台作业与管理任务保留余量。
- liveness 反映进程是否仍能工作；readiness 反映是否适合接收流量，必要依赖检查要有短超时。
- 不因临时外部服务故障机械触发全部实例重启；不让健康端点泄漏配置或执行昂贵业务查询。
- 输出结构化日志，包含请求关联、操作、状态和耗时；脱敏密码、令牌、认证头及个人敏感信息。
- 按需求增加指标、追踪和告警，先回答具体运营问题，不强制每个项目引入完整可观测平台。

参阅 [FastAPI 部署概念](https://fastapi.tiangolo.com/deployment/concepts/) 和 [生产禁止 reload](https://fastapi.tiangolo.com/deployment/manually/)。
采用编排器时，按其 [liveness/readiness 语义](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/) 配置探针；这不要求项目使用 Kubernetes。

## 渐进重构与升级

在现有项目先记录当前行为和边界，再针对一个业务模块或风险点形成小批次变更。
先增加有价值的特征测试，再迁移路由、用例或数据访问职责；避免同时更换布局、ORM、数据库与部署平台。
保留兼容接口或明确迁移路径，清除旧实现前确认调用方已迁移；重要取舍记录在简短 ADR 中。

升级前读取实际版本及官方迁移说明；更新解析结果后按影响选择下表验证，不宣称某一版本永久最新。

| 受影响依赖或行为 | 核对重点 |
|---|---|
| FastAPI／Starlette | 路由、错误码、dependency scope、lifespan、streaming、TestClient |
| Pydantic／settings | 必填与可空、别名、校验、序列化、配置优先级、OpenAPI |
| SQLAlchemy／数据库驱动 | Session／事务、加载、连接池、类型、savepoint 与真实提交 |
| Alembic／数据库版本 | 生成差异、已有迁移执行、DDL 锁和旧数据升级 |
| HTTPX／HTTPX2／异步测试插件 | TestClient 所需依赖、transport、超时、生命周期、后端和事件循环作用域 |
| Python／工具链 | 支持范围、类型检查、构建、运行镜像与 CI 一致性 |

比较输入输出与 OpenAPI 的语义差异，避免只提交巨大快照而不解释破坏性变化。
升级一个合理的依赖集合，运行相关门禁，说明兼容性和部署／恢复步骤；不要通过删除失败测试“完成升级”。

## 交付说明与完成标准

README 至少说明安装、配置、启动、测试、代码质量命令、数据库迁移入口，以及新增业务模块的正确位置。
说明实际依赖的数据库／外部服务、关键设计取舍和生产运行差异；保证命令可复制且路径真实存在。
新项目至少完成一个代表性业务流程与相应验证，再根据需求扩展，不用大量空目录代替可运行结果。
最终报告列出已实现内容、实际执行的检查与结果，以及未执行项及原因；不要把语法检查写成集成测试通过。
如果环境缺少数据库、凭证或网络，给出可执行的剩余验证步骤；仅在真实证据支持时声明可运行或已验证。
