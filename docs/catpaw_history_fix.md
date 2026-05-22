# CatPaw 对话历史丢失问题 - 诊断与解决方案

## 问题诊断

### 根本原因
Windows 用户目录路径包含中文字符 `C:\Users\乃恩\`，导致 CatPaw (基于 Electron/VS Code) 
在处理路径时出现编码混乱。

### 证据链

1. **PowerShell 直接报错**：访问 `C:\Users\乃恩\...` 路径时报 "第二个路径段不得为驱动器或 UNC 名称"
2. **cmd.exe UTF-8 模式 (chcp 65001) 复制失败**：报 "文件名、目录名或卷标语法不正确"
3. **storage.json 编码错乱**：用户名 `乃恩` 被错误编码为 `涔冩仼`（GBK→UTF-8 乱码）
4. **对话历史为空**：`chat.ChatSessionStore.index` = `{"version":1,"entries":{}}`
5. **只有 GBK 编码 (chcp 936) 才能正确访问中文路径**

### 结论
CatPaw 内部某些组件使用 UTF-8 处理路径，而 Windows 中文用户目录使用 GBK 编码，
导致路径解析错误，对话历史无法正确读写或从云端同步加载。

---

## 解决方案

### 方案一：创建 Windows 符号链接（推荐，最简单）

1. 以管理员身份打开 cmd.exe（不是 PowerShell）
2. 执行：
   ```cmd
   mklink /J C:\CatPawUser "C:\Users\乃恩"
   ```
3. 然后设置 CatPaw 使用这个符号链接路径（需 CatPaw 支持，或见方案三）

### 方案二：创建新的英文用户名（最彻底）

1. 在 Windows 设置 → 账户 → 家庭和其他用户中创建一个新用户
2. 用户名使用纯英文（如 `dev`）
3. 将 CatPaw 项目复制到新用户目录下使用

### 方案三：修改 CatPaw 数据存储路径（需 CatPaw 支持自定义路径）

CatPaw 基于 VS Code，可以通过环境变量修改数据目录：

```cmd
:: 设置 CatPaw 使用纯英文路径作为数据目录
set VSCODE_APPDATA=C:\CatPawData
set VSCODE_USER_DATA_DIR=C:\CatPawData\User

:: 然后从命令行启动 CatPaw
catpaw.exe
```

> 注意：具体环境变量名需参考 CatPaw 官方文档，以上是 VS Code 的通用方案。

### 方案四：将项目移到纯英文路径（部分缓解）

虽然这不能解决 CatPaw 自身数据存储在中文路径下的问题，但可以确保项目文件访问正常：

```cmd
:: 在 E: 盘创建纯英文项目路径
mkdir E:\Projects
mklink /J E:\Projects\meal-decision-copilot "E:\LangchainProject\langvenv\meituan\meal-decision-copilot"
```

---

## 日常使用建议

1. **重要对话及时收藏**：点击对话右上角 "收藏当前对话" 按钮
2. **关键决策记录到项目文档**：将重要的对话结论写入 docs/ 目录
3. **反馈给美团团队**：到 CatPaw 官方社区反馈中文路径兼容性问题
