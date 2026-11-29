# 上传到自己的 GitHub 仓库

上传的是项目解压后的工作文件。进入解压出的 `fastapi-best-practices` 目录后，应能直接看到 `README.md`、`skills/`、`scripts/` 和 `docs/`。

## 方式一：新建空仓库后用 Git 推送

适用于新仓库，能够完整保留项目中的目录和配置文件。

1. 在 GitHub 新建仓库，建议名称为 `fastapi-best-practices`。按自己的需要选择可见性。
2. 首次创建时保持空仓库，不预先添加 README、许可证或忽略文件，避免与本项目的首次提交冲突。
3. 复制仓库页面提供的真实远程地址。
4. 在解压后的项目根目录打开终端，完成本地校验并上传。

下面的 `YOUR_USERNAME` 和仓库名是占位符，执行前替换为自己的实际地址。命令行应已配置 GitHub 身份验证。

```bash
cd fastapi-best-practices
python3 scripts/validate_skill.py
git init -b main
git add .
git commit -m "Initial FastAPI best practices skill"
git remote add origin https://github.com/YOUR_USERNAME/fastapi-best-practices.git
git push -u origin main
```

Windows 中可将校验命令替换为 `py -3 scripts/validate_skill.py`。

完成后打开仓库首页，确认 README 正常显示，`skills/fastapi-best-practices/SKILL.md` 及其参考资料齐全，然后查看 Actions 中的 `Validate skill` 结果。

依据：[GitHub 官方说明：添加本地项目](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)。

## 方式二：上传到已有仓库

已有仓库可能已经包含 README、历史提交和自己的工作流。先克隆，再合并文件：

```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
cd YOUR_REPOSITORY
```

把本项目需要的文件复制进已克隆目录。对同名 README 和配置文件，合并内容，保留该仓库已有的说明和约定。不要覆盖该仓库的 `.git` 目录。

如把本项目整体放在已有仓库的子目录内，应相应调整工作流位置及校验命令；GitHub 工作流需要位于仓库根目录的 `.github/workflows/`。

确认差异后提交：

```bash
python3 scripts/validate_skill.py
git status
git diff
git add .
git commit -m "Add FastAPI best practices skill"
git push
```

不需要强制推送。如果远程已有更新，先按该仓库的协作方式拉取并解决差异。

## 方式三：GitHub 网页上传

1. 打开自己的仓库，选择 **Add file → Upload files**；空仓库可使用页面中的上传入口。
2. 将解压后项目目录**里面的文件和目录**拖入上传区，保留目录层级，使 `README.md` 位于仓库根目录。
3. 确认 `.github/`、`.gitignore` 等配置文件也已加入；操作系统文件管理器可能默认隐藏它们。
4. 填写提交说明，按页面提供的方式提交或发起 PR。
5. 检查仓库文件和 Actions 结果。

需要浏览器正常展示源码和自动校验时，应上传解压后的文件；单独提交 ZIP 只会得到一个归档文件。

依据：[GitHub 官方说明：向仓库添加文件](https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository)。

## 上传后建议填写的信息

- **Description**：用于创建、扩展、审查和维护 FastAPI 项目的中文最佳实践 skill。
- **Topics**：`fastapi`、`python`、`agent-skills`、`best-practices`、`software-architecture`。
- **许可证**：由仓库所有者选择后添加；本项目包未预设。

项目包不含预配置的 Git remote 或提交身份；首次上传使用你自己的仓库地址与 Git 配置。
