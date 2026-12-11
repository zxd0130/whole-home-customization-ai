# 全屋定制 AI 中台 Demo

> 在线演示（GitHub Pages）：<https://zxd0130.github.io/whole-home-customization-ai/>

从自然语言请求生成需求卡片、知识引用、板件排版、BOM 和模拟报价。左侧栏保存本次浏览器会话的历史对话，输入框内提供主卧、厨房、电视柜、板材和简约衣柜五个快捷问题。点选快捷问题会填入输入框，发送后开始生成。历史会话在当前 Streamlit 会话内保留，刷新页面后重置。

## 在线演示

`docs/` 目录是可直接打开的浏览器演示页，已发布到 GitHub Pages。它预置了五个快捷问题和同类问题的真实运行结果快照，用浏览器打开即可查看对话、意图路由、需求卡片、知识引用、拆单排版和报价。侧栏还可以开启「DeepSeek 直接回答」：填入自己的 API 密钥后，消息由浏览器直接发送到 `api.deepseek.com`，密钥只保存在当前标签页，不会写入仓库或本站服务器。静态页的本地流程不执行 Python 代码；报价口径/门店重算等完整能力请按下方步骤在本地运行 Streamlit 版。

## 启动与测试

需要 Python 3.11+、Streamlit 1.51+、Pydantic 2、pandas、jieba 和 pytest。推荐环境同时提供 LangGraph 和 rank-bm25。应用支持本地定制演示和 DeepSeek 直接对话两种模式。

```powershell
python -m pip install -r requirements.txt
$env:STREAMLIT_SERVER_ADDRESS = "127.0.0.1"
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = "false"
streamlit run app.py
pytest tests
```

如果 Windows 的命令启动器报 DLL 或路径错误，可使用同一 Python 环境的模块入口。

```powershell
python -m streamlit run app.py
python -m pytest tests
```

在 PyCharm 中，选择「Streamlit Demo」运行配置即可启动。直接运行 `app.py` 也会启动本地 Streamlit 服务，运行窗口会显示访问地址。

依赖缺失时可使用本地 wheel 目录安装。将 `<本地 wheel 目录>` 替换成已包含上述包及其依赖的路径。

```powershell
python -m pip install --no-index --find-links "<本地 wheel 目录>" "streamlit>=1.51" "pydantic>=2" pandas jieba rank-bm25 langgraph pytest
```

LangGraph 无法导入时，应用自动切换到纯函数状态机，`run_graph(state: dict) -> dict` 接口、条件分支和追踪字段一致。rank-bm25 无法导入时，应用以本地 BM25 Okapi 实现继续检索。当前编排后端显示在侧边栏。

## 五分钟演示脚本

| 时间 | 操作 | 展示 |
| --- | --- | --- |
| 0:00–1:00 | 点输入框内的「主卧方案与报价」，再点发送 | 模拟 SSE、投影面积含税结果、报价节点顺序和四层候选 |
| 1:00–2:00 | 点「开启新对话」，再点「厨房展开报价」并发送 | 展开面积口径、石英石台面、BOM 和含税汇总 |
| 2:00–3:00 | 点「开启新对话」，再点「电视柜拆单」并发送 | 拆单分支、标准板 SVG、纹理分组和利用率 |
| 3:00–4:00 | 点「板材环保问答」并发送，再点「简约衣柜方案」并发送 | 材料问答及设计咨询两条路径，打开检索页核对 doc_id、父块和命中段落 |
| 4:00–5:00 | 在左侧「历史会话」切回第一条对话，输入「帮我安排一下」并发送 | 会话切换与上下文恢复、模拟澄清中断、追踪中的 `clarify_node`，最后切到架构说明 |

四层路由的独立输入依次可用「请给主卧衣柜报价」「百隆缓冲铰链寿命」「主卧衣柜，2700×2200×600 mm，原木风，预算 7300」「你好」。

## 连续问答

关闭「DeepSeek 直接回答」，在同一个对话里依次发送「主卧衣柜适合什么板材？」「那厨房地柜呢？」和「为什么推荐这个？」。回答会显示结论、依据和知识库引用，「演示详情 → 知识检索」可以查看实际命中的证据。点击「开启新对话」即可清空当前对话的上下文，左侧历史会话可随时切回之前的对话。

报价也支持补充信息。先发「主卧衣柜按展开面积报价」，再补「宽 3000、高 2400、深 600 mm，5 扇门，2 个抽屉」，系统会沿用上轮的柜体和计价口径。

## DeepSeek 直接回答

在 Windows 可用以下命令无回显录入 API 密钥。密钥用 Windows DPAPI 加密，保存在当前用户的本机应用数据目录。也可以给运行进程设置 `DEEPSEEK_API_KEY`，进程环境变量优先。

```powershell
python -m core.agents.deepseek_key
```

打开侧栏的「DeepSeek 直接回答」后，消息会交给 `deepseek-flash`，并附带当前会话最近的 DeepSeek 对话。调用失败时显示错误。关闭开关后，本地流程继续使用当前会话的本地上下文，支持带引用的问答、拆单和报价。[DeepSeek API 文档](https://api-docs.deepseek.com/)

在输入框按 Enter 发送，按 Shift+Enter 换行。发送后第一段内容到达前会显示「正在思考」，DeepSeek 的回答随返回的流式数据逐段显示。

## 业务口径

- 柜体宽、高、深使用毫米。自然语言输入支持带单位的简写和 `宽×高×深`。点选快捷问题会带入对应场景预设，显式输入会覆盖对应槽位。自由输入时，拆单和报价需要提供柜体类型及三维尺寸。
- 排版按材质、板厚和纹理分板，使用 4 mm 锯缝。图示标准板竖放，竖边 2440 mm，横边 1220 mm。利用率为板件面积除以所用标准板总面积，以百分比保留一位小数。拆单采用 18 mm 板默认值和 150 mm 抽屉节距。
- 投影报价按正面宽乘高结算柜体与门板，展开报价按板件面积结算，两种口径均另列五金和台面。金额按 13% 的演示税率计算，四舍五入到分。报价幂等记录保存在当前进程内。

生产替换清单：意图索引与模型分类器、LangGraph 持久化检查点、Qwen3-Embedding + Milvus + RRF + cross-encoder、工厂拆单服务、门店价格与持久化幂等、链路监控与真实 SSE。
