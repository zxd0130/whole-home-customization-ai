- # 全屋定制 AI 中台 Demo（面试演示版）

  ## 背景
  候选人赵肖迪，AI 应用开发工程师，3 年经验。本 demo 用于面试演示，
  目的不是做完整产品，而是把已验证的 AI 中台架构（意图路由 + LangGraph 编排 +
  RAG + Tool Calling + 工程化兜底）落地到"全屋定制"业务域，证明架构可迁移。

  ## 主链路
  自然语言需求 -> 四层意图路由 -> LangGraph 条件边分支 ->
  (需求解析 | 知识检索 | 拆单 | 报价 | 澄清) -> 结构化输出 -> 可视化

  ## 技术栈
  - Python 3.11+
  - Streamlit（唯一 UI）
  - langgraph（编排），安装失败则用纯函数状态机 fallback，State 字典接口不变
  - rank_bm25 + jieba（mock RAG 检索），不装 Milvus / 不调外部 API
  - pandas、标准库
  - 禁止：数据库、FastAPI、真实 LLM 调用、网络请求

  ## 项目结构
  - app.py                          Streamlit 入口，只做展示
  - core/state.py                   GraphState TypedDict
  - core/graph.py                   LangGraph 编排 + 条件边
  - core/router.py                  四层意图路由
  - core/agents/                    requirement / design / cutlist / quote / clarify
  - core/tools/                     tool_generate_cutlist / bom / quote / lookup_knowledge
  - core/rag.py                     父子块 + BM25 + 简单 rerank
  - core/models.py                  Pydantic 数据契约
  - core/mock_data.py               场景、知识库、单价表、意图库
  - tests/test_core.py              pytest 验收
  - README.md                       运行方式 + 5 分钟演示脚本

  ## 核心业务常量
  - 标准板 2440x1220，默认板厚 18mm，锯缝 4mm
  - 封边：可见边 2mm、隐蔽边 1mm、不可见不封
  - 纹理 length 沿 2440 / width 沿 1220，同板必须一致，冲突换板
  - 环保等级 E0 / ENF；报价口径支持"投影面积 / 展开面积"两种

  ## 代码规范
  - 全函数类型注解，数据用 Pydantic
  - 所有节点写 trace 记录：{node, input_summary, output_summary, latency_ms, route_layer}
  - 业务逻辑不进 app.py
  - mock 数据全部集中在 core/mock_data.py
  - 错误抛 DemoError