# 架构、模块边界与可读性

## 目录

- 选择结构规模
- 组织代码与导入
- 划分职责和协作边界
- 工厂与配置
- 阅读和演进规则
- 新增业务模块流程

## 选择结构规模

先明确业务能力与主要调用路径，再选择文件布局。文件夹数量不代表设计成熟度。

| 条件 | 选择 | 避免 |
| --- | --- | --- |
| 单个小功能、少量路由 | 一个包内的入口、schema、router；有实质规则再提取 service | 每个路由都配置接口、工厂、仓储与基类 |
| 多个业务能力、共同部署 | 按 `users`、`orders`、`catalog` 等能力分模块 | 全项目共用不断膨胀的 `crud.py` 或 `services.py` |
| 复杂不变量、多个执行入口 | 应用用例编排，领域函数保持规则可独立测试 | 把 HTTP、数据库和业务规则混在一个对象 |
| 独立团队、确有独立扩缩容/发布需求 | 先评估进程/服务隔离成本，再拆服务 | 为潜在需求提前引入分布式事务与消息基础设施 |

按业务分包是本 skill 的默认设计取舍，不是 FastAPI 的强制目录。官方支持使用 `APIRouter` 拆分应用，参考 [Bigger Applications](https://fastapi.tiangolo.com/tutorial/bigger-applications/)。

## 组织代码与导入

对需要持续维护的多模块应用，可采用下面的路径约定。`<package>` 替换为一个有效、稳定的 Python 包名；只创建当前有内容的文件。

| 路径 | 职责 | 创建条件 |
| --- | --- | --- |
| `pyproject.toml` | 包元数据、Python 范围、依赖、工具配置 | 项目基线 |
| 所选工具的锁文件 | 可复现的解析结果 | 使用锁文件的工作流 |
| `src/<package>/__init__.py` | Python 包入口，保持轻量 | 使用 src 布局 |
| `src/<package>/main.py` | `create_app()`、注册路由和处理器 | 应用入口 |
| `src/<package>/config.py` | 类型化全局配置 | 有运行配置 |
| `src/<package>/lifespan.py` | 应用资源的创建和关闭 | 入口过长或有多个资源 |
| `src/<package>/db.py` | engine/session factory、数据库基础设施 | 使用数据库 |
| `src/<package>/api/router.py` | 聚合模块路由和版本前缀 | 多模块/多版本需要 |
| `src/<package>/features/orders/router.py` | 订单 HTTP 接口 | 有订单能力 |
| `src/<package>/features/orders/schemas.py` | 订单请求/响应模型 | 有接口模型 |
| `src/<package>/features/orders/service.py` | 订单用例、规则与事务编排 | 存在业务规则/复用 |
| `src/<package>/features/orders/queries.py` 或 `repository.py` | 内聚的数据访问 | 复杂/重复查询或需要替换边界 |
| `src/<package>/features/orders/models.py` | 持久化模型 | 使用 ORM |
| `src/<package>/features/orders/dependencies.py` | 组装服务、请求上下文 | 有模块依赖 |
| `src/<package>/features/orders/exceptions.py` | 业务异常 | 有需要复用的错误类型 |
| `src/<package>/integrations/<provider>/client.py` | 外部系统适配器 | 依赖外部服务 |
| `tests/` | 按业务或测试层次组织 | 有行为需要验证 |
| `alembic/` 与 `alembic.ini` | schema 演进 | 使用 Alembic |
| `.env.example` | 变量名、非敏感示例与说明 | 使用环境变量 |
| `README.md` | 真实的运行、测试和扩展说明 | 完整项目交付 |

`features/` 这一层可省略，例如直接使用 `<package>/orders/`；已有项目选一种并保持一致。小应用也可用顶层 `<package>/`，不要为了 src 布局做无收益迁移。

采用 src 布局时：

1. 明确构建后端和包发现配置；开发使用可编辑安装，构建/部署验证普通安装。
2. 使用 `<package>.features.orders` 等正常包导入；不要导入 `src.*`，不要用 `sys.path` 修改掩盖打包缺失。
3. 使 README、容器、测试与启动命令指向同一个包入口。若采用 Uvicorn factory，入口为 `<package>.main:create_app` 并使用 `--factory`。
4. 至少验证安装后可以导入包。需要分发构建产物时，从产物安装并验证启动，防止只在仓库根目录可用。

这些取舍借鉴 [PyPA 的 src layout 说明](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/)。

## 划分职责和协作边界

| 层/部件 | 应负责 | 不应负责 |
| --- | --- | --- |
| router | HTTP 参数、依赖、状态码、响应契约 | 大段业务流程、拼装任意 SQL、内部重试循环 |
| dependencies | 请求上下文、资源获取、身份和授权入口、组装依赖 | 隐藏写入、关键事务提交、只有 HTTP 才能执行的业务规则 |
| service/用例 | 业务决策、对象授权策略、协调数据访问、明确事务所有者 | 依赖 `Request` 或 FastAPI `Depends` 才能运行 |
| 数据访问 | 过滤、查询、持久化、必要 `flush`，公开明确方法 | 擅自 `commit`、返回 HTTP 响应 |
| 领域函数 | 稳定的不变量、计算、状态转换 | 网络、环境变量、框架全局状态 |
| integration adapter | 外部协议、超时、错误转换、数据映射 | 向全项目传播第三方 SDK 类型 |

业务 service 可以使用 SQLAlchemy Session；不要仅为形式纯粹复制一套实体和仓储。只有隔离具体依赖能解决实际变化、测试或复用问题时，才增加 `Protocol`/接口。

对于只有两三行的简单 CRUD，可先将查询放入 service。出现复杂查询、复用、跨入口或事务组合后再提取。不要生成所有实体共用的万能 CRUD 层来隐藏业务意图。

### 跨模块协作

- 明确谁拥有数据和不变量。订单模块调用库存公开的预留能力，避免直接改库存内部 ORM 属性。
- 同进程协作优先普通函数/服务调用；不要为了分层把内部调用改成 HTTP。
- 用外层用例协调需要共同提交的操作；被调用模块不擅自提交。
- 仅在存在异步解耦或可靠交付需求时考虑事件、队列和 outbox，并定义重试/幂等语义。
- 只将稳定且确实被多个模块使用的代码放入 `shared`/`common`；避免把业务归属不清的代码全部搬进去。
- 需要跨模块报表/读模型时，把跨域查询集中在明确的查询边界并记录耦合，不宣称所有 join 都违背模块化。

### 依赖方向

入口组装业务模块与基础设施；router 调用用例；用例调用规则与数据访问/集成接口。共享基础设施不导入 router，业务模块不导入 `main.app`。通过依赖注入或工厂传递资源，不从其他模块获取全局运行实例。

如出现循环 import，先重新判断职责与所有权；不要用到处放置函数内部 import 或 `Any` 作为默认修复。

## 工厂与配置

使用 `create_app(settings: Settings | None = None) -> FastAPI` 这一类可注入的应用工厂，使每个测试可以创建独立实例。借鉴 [Flask application factories](https://flask.palletsprojects.com/en/stable/patterns/appfactories/) 的组装方式；资源仍按 FastAPI 的 lifespan 管理。

执行顺序：

1. 在工厂内获取/接收配置，验证必要参数；注册路由、中间件和异常处理。
2. 在 lifespan 内创建与关闭客户端、连接池和其他运行资源；支持启动失败时清理已创建资源。
3. 通过有类型的 accessor/dependency 获取应用状态；不要在所有业务文件里随意读取 `app.state`。
4. 通过依赖覆盖或显式传参替换测试资源。缓存配置时提供清理路径，避免测试之间串配置。

允许薄入口导出 `app = create_app()`，但它不应连接数据库、执行迁移或发起网络请求。对测试需要频繁改配置的项目，优先工厂入口。

配置采用 `pydantic-settings` 的 `BaseSettings` 与类型校验，参考 [Settings Management](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)。集中描述变量、默认值与环境差异；大型模块才拆分专属配置，不让各文件自行读取环境变量。

- 必需秘密缺失时明确失败；不要在生产路径自动使用 `changeme` 或随机生成每次启动都变化的认证密钥。
- 本地 `.env` 不进入版本控制；`.env.example` 只包含无敏感值的样例。不要要求测试读取真实生产配置。
- `SecretStr` 等展示保护不等于加密，也不阻止主动取值后被日志泄漏。
- 对环境来源优先级、容器变量、测试覆盖有依赖时，写针对性的配置测试。

## 阅读和演进规则

1. 用业务名称表达意图，例如 `reserve_inventory`、`cancel_order`；避免 `handle_data`、`Manager` 或含糊的 `process`。
2. 为公共函数、边界类型和返回值写有意义的类型注解。不要用大范围 `Any`、`type: ignore` 掩盖未理解的接口。
3. 控制嵌套、提前返回、提取有名称的规则；不要为了任意行数限制拆成无法顺序阅读的小函数。
4. 注释说明业务原因、边界条件与取舍；不要重复代码字面含义。文档字符串只在接口语义、异常、副作用需要说明时展开。
5. 优先显式组合与少量普通函数；有状态或确有聚合价值时使用类。避免深继承、导入副作用、元编程注册和全局可变单例。
6. 只有对后续修改有实际约束的决定才记录简短 ADR；小项目在 README 写清即可。
7. 变更前指出受影响的模块、契约、迁移和测试；一次修改只承担清楚的目的。

## 新增业务模块流程

以新增 `orders` 为例，执行下面的最小步骤，并在项目 README 提供与实际代码相符的版本：

1. 明确用例、输入/输出、身份/对象授权、错误与事务边界。
2. 创建实际需要的 schema、router 和 service；确有持久化再增加模型/查询和迁移。
3. 在明确的聚合入口注册 router，沿用前缀、标签和 operation ID 约定。
4. 添加正常路径和关键失败路径测试，覆盖新边界而非框架已有行为。
5. 更新运行配置和文档；确认没有循环导入、重复基础设施和未完成占位。

可扩展性的验收问题是：下一位维护者能否找到规则，增加一项用例而不修改大量无关模块，并用测试确认既有行为保持稳定。
