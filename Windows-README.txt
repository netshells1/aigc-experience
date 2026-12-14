AIGC Experience —— Windows 使用说明
================================

一、环境要求
1. 安装 Python 3.10 或更高版本
   下载：https://www.python.org/downloads/
   安装时务必勾选「Add python.exe to PATH」
2. 能访问外网（安装依赖 + 调用火山方舟生成）

二、启动
1. 解压本压缩包到任意目录（路径尽量不要含中文/空格）
2. 双击 start.bat
3. 首次运行会自动创建虚拟环境并安装依赖，稍等即可
4. 浏览器打开：http://localhost:8000
   取图页：http://localhost:8000/pickup

三、配置 API Key（真实生成）
1. 用记事本打开同目录下的 .env
2. 填写：
   ARK_API_KEY=你的方舟APIKey
3. 保存后重新双击 start.bat
4. 页面右上角显示「Seedream 生成」即为真实模式
   （未配置 Key 时为演示模式，本地滤镜）

四、常见问题
- 提示找不到 Python：重新安装并勾选 PATH，或重启电脑后再试
- 端口被占用：修改 .env 里的 PORT=8001，再用新端口访问
- 防火墙弹窗：允许 Python 访问专用/公用网络
- 摄像头不可用：用 Chrome/Edge，并允许网站使用摄像头

五、目录说明
- start.bat          一键启动
- .env / .env.example 配置
- styles.yaml        风格提示词
- frontend/          前端页面
- backend/           后端服务
- data/              本地数据库（运行后自动生成）
- output/            生成图片输出目录
