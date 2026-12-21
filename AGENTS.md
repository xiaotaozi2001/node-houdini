# node-houdini 项目提交规范

本仓库公开发布。默认远端为 https://github.com/xiaotaozi2001/node-houdini.git，主分支为 main。仅在用户明确要求发布时推送，先核对远端与待提交清单，禁止强推。

## 项目变量

| 变量 | 用途 |
| --- | --- |
| AI_CLOTH_ROOT | 本地项目根目录，供 HDA 定位 scripts/solve.py |
| AI_CLOTH_PYTHON | 外部 CPU 环境的 Python 可执行文件 |
| AI_CLOTH_NEDO | 可选，上游 NeDO 根目录，默认 third_party/nedo |

只在本机设置实际值。禁止把用户名、盘符、凭据或完整环境配置写入仓库。

## 目录与边界

- src/ai_cloth/ui 只定义参数界面与回调绑定。houdini 负责采样、缓存、回放和外部进程，各自独立成文件。
- core、collision、repair 分别负责共享模型及几何、接触检测、局部优化。算法代码不得导入 hou 或 Qt。
- scripts 仅放构建、命令行入口和检查。tests 使用合成数据，不依赖内部镜头。
- 第三方原始仓库、模型权重、安装包和上游测试不入库。保留来源链接与许可说明。MCP 集成只发布接入说明及自研扩展。
- 内部需求、开发计划、报告、截图、场景、缓存、个人配置及实验目录不提交。仅发布 hda/ 内经审查的 HDA。更新时用 hotl -X 展开核对内容并清理本机路径，重新验证后更新 scripts/check_public.py 的 SHA-256 清单。新增公开文件类型先评审，再同步修改忽略规则与检查脚本。

## 提交流程

1. 新克隆执行 git config --local core.hooksPath .githooks。提交钩子只检查暂存区，不能代替人工复核。
2. 执行 python -m unittest discover -s tests。改动 Houdini 集成时按 README 重建并执行 tests/check_hda.py。
3. 按路径暂存，禁止 git add .、强制添加或绕过检查。运行 git diff --cached --check、python scripts/check_public.py 和 git diff --cached，复核文件、来源与敏感内容。
4. 使用 type(scope): summary，常用类型为 feat、fix、refactor、test、docs、chore。一次提交只处理一个主题。
5. 发布前检查 git remote -v 和待推送的全部提交。推送后核对远端分支提交号。不得将未验证的能力描述为已交付。
