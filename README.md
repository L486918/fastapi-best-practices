# FastAPI Best Practices Skill

用于指导 AI 编程助手创建、扩展、重构、审查和升级 FastAPI 项目的中文 skill。

核心目标：**代码容易阅读，业务边界明确，新功能容易加入，依赖与数据库能够渐进升级。**

本仓库存放可复用的技能规则、专题参考和维护工具。具体 FastAPI 应用的代码与依赖由实际业务需求决定。

## 快速入口

- [技能主文件](skills/fastapi-best-practices/SKILL.md)：任务判断、结构选择、执行流程和交付标准。
- [上传到 GitHub](docs/UPLOAD_TO_GITHUB.md)：新仓库、已有仓库和网页上传步骤。
- [维护说明](docs/MAINTENANCE.md)：修改规则、核验版本、检查导出和发布内容。
- [资料来源](skills/fastapi-best-practices/references/sources.md)：原文、官方文档与跨框架借鉴。

## 适用任务

| 任务 | skill 重点 |
| --- | --- |
| 新建项目 | 选择与规模相符的结构，完成可运行用例、配置、测试和运行说明 |
| 新增业务模块 | 明确 API、授权、事务、跨模块协作与回归测试 |
| 修复或重构 | 先定位具体行为，沿用有效约定，控制修改范围 |
| 代码审查 | 识别正确性、安全、生命周期和可维护性问题，并给出验证方法 |
| 框架或依赖升级 | 检查版本兼容、输入输出、OpenAPI、事务、清理与迁移行为 |

## 设计原则

1. **按规模组织。** 小服务保持简单；多业务项目优先按业务能力分包；出现真实需求后再增加抽象。
2. **职责明确。** 路由处理 HTTP，业务规则由可复用用例承担，数据访问与外部集成保持清楚边界。
3. **资源有生命周期。** 根据驱动选择同步或异步，明确应用、请求及后台任务各自拥有的资源。
4. **写入有事务所有者。** 成功响应前完成必要提交，依靠数据库约束处理并发不变量。
5. **契约可维护。** 明确输入输出、PATCH、错误、授权和分页，保留已有接口兼容性。
6. **交付可验证。** 测试覆盖实际风险，命令对应真实文件，未执行的检查如实说明。

## 仓库结构

| 路径 | 用途 |
| --- | --- |
| `skills/fastapi-best-practices/SKILL.md` | 可安装技能的入口 |
| `skills/fastapi-best-practices/agents/openai.yaml` | 客户端展示与调用元数据 |
| `skills/fastapi-best-practices/assets/icon.svg` | 技能图标 |
| `skills/fastapi-best-practices/references/` | 五份按任务加载的专题参考 |
| `scripts/validate_skill.py` | 只读、离线的结构与内容检查 |
| `docs/` | 上传与维护指引 |
| `.github/workflows/validate.yml` | 推送、PR 和手动触发的校验工作流 |

## 使用方法

### 作为技能导入

完整的技能单元是 **`skills/fastapi-best-practices/` 目录**。通过所使用客户端支持的技能导入方式安装这个目录，保留其中的 `agents/`、`assets/` 和 `references/`。

客户端的安装路径和导入入口以该客户端当前文档为准。`agents/openai.yaml` 包含产品相关元数据；它不代表已在所有客户端完成兼容性验证。

在支持显式技能调用的客户端中，可使用：

```text
使用 $fastapi-best-practices 创建一个库存管理 FastAPI 项目。
使用 PostgreSQL，需要商品、库存和入出库模块。
请完成代码、迁移、必要测试，以及运行和扩展说明。
```

```text
使用 $fastapi-best-practices，为现有项目增加订单模块。
沿用当前 ORM、包管理工具和目录约定，明确事务边界并补充相关测试。
```

```text
使用 $fastapi-best-practices 审查这个项目的可维护性。
优先处理影响正确性和后续扩展的问题，保持现有 API 兼容。
```

```text
使用 $fastapi-best-practices 升级这个项目的 FastAPI 与 Pydantic。
先确认现有依赖组合，按官方迁移指南修改，并验证接口和生命周期行为。
```

### 直接在仓库中使用

具备文件读取能力的编程助手也可以直接读取规则：

```text
请阅读 skills/fastapi-best-practices/SKILL.md，按其中的工作流程处理这个 FastAPI 项目。
根据任务需要再读取 references 中的相关章节，并实际完成代码与必要验证。
```

### 阅读专题参考

| 参考 | 内容 |
| --- | --- |
| [架构与模块](skills/fastapi-best-practices/references/architecture.md) | 结构规模、导入、分层、工厂、配置与可读性 |
| [运行时与数据](skills/fastapi-best-practices/references/runtime-and-data.md) | async/sync、lifespan、HTTP、事务、查询与迁移 |
| [API 与安全](skills/fastapi-best-practices/references/api-and-security.md) | 模型、PATCH、响应、错误、认证与对象授权 |
| [测试与维护](skills/fastapi-best-practices/references/testing-and-maintenance.md) | 测试生命周期、数据库隔离、CI、部署与升级 |
| [来源与版本](skills/fastapi-best-practices/references/sources.md) | 原文采纳范围、第一方依据与版本再核验 |

## 本地校验

需要 **Python 3.11 或以上版本**。校验脚本仅使用标准库，无需安装 FastAPI、数据库或其他第三方包。

从仓库根目录执行：

```bash
python3 scripts/validate_skill.py
```

Windows 可使用：

```powershell
py -3 scripts/validate_skill.py
```

也可以检查一份独立复制的技能目录：

```bash
python3 scripts/validate_skill.py --skill-dir /path/to/fastapi-best-practices
```

检查包括必需文件、本仓库约定的 front matter、名称与描述、本地文件引用、元数据及图标、Python 示例语法，以及已知的安装环境标记。脚本不执行文档中的代码、不修改文件、不访问网络。

这是有明确边界的结构检查：它不承担完整 YAML 解析、公网链接可用性验证、所有客户端兼容性验证或具体 FastAPI 应用的集成测试。

## GitHub Actions

提交后的 `Validate skill` 工作流执行相同的离线校验命令。工作流只申请仓库读取权限，不发布应用，也不自动修改仓库。

使用 GitHub 托管的 Ubuntu runner 和其预装 Python，checkout action 版本见工作流文件。若改为自托管 runner，需自行提供匹配的运行环境。

项目包已在本地运行校验；GitHub 上的首次运行结果需在上传后查看仓库的 **Actions** 页面。

## 维护与更新

修改工作流程时编辑 `SKILL.md`；增加细节时编辑对应参考，保持主文件精简。变更版本敏感建议时检查相应版本的官方文档，并更新准确的查阅记录。

仓库中的修改需要通过各客户端支持的方式更新到已安装副本。详细流程见 [维护说明](docs/MAINTENANCE.md)。

## 来源

本 skill 从 [FastAPI 最佳实践中文文档](https://hellowac.github.io/fastapi-best-practices-zh-cn/) 出发，参考其 [英文原作](https://github.com/zhanymkanov/fastapi-best-practices)，并结合 FastAPI、Pydantic、SQLAlchemy 等官方资料，以及 Flask、NestJS、Django 中适用的工程经验。

来源归属、采纳范围与版本敏感项保留在 [sources.md](skills/fastapi-best-practices/references/sources.md)。资料查阅日期不代表具体依赖组合的兼容性保证。

## 许可证

本项目包未预设开源许可证。仓库所有者可按预期使用方式选择并添加 `LICENSE`，同时保留必要的来源说明。
