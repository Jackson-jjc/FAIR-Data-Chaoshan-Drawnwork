# Step 2: 潮汕抽纱视觉遗产分析系统

> Evidence-Linked Visual Heritage Analytics for Chaoshan Drawnwork  
> Target: ACM JOCCH Special Issue "Visual Heritage" + GCH 2026

## 系统架构

```
step2_visual_analytics/
├── server.py              # FastAPI 后端 (14 API 端点)
├── requirements.txt       # Python 依赖
├── run_step2.slurm        # SLURM 计算节点部署
├── launch_dev.sh          # 开发环境快速启动
├── README.md              # 本文件
└── static/                # 前端 SPA
    ├── index.html          # 主页面
    ├── css/
    │   └── style.css       # 遗产风格设计系统
    └── js/
        ├── app.js           # 主控制器
        ├── store.js         # 全局状态管理
        ├── utils.js         # 工具函数
        ├── views/
        │   ├── evidence-browser.js   # V1 多模态证据浏览器 (Hero)
        │   ├── timeline.js           # V2 时间线/时期视图
        │   ├── knowledge-graph.js    # V3 知识图谱 (D3 力导向)
        │   ├── tvea-gallery.js       # V4 视觉证据画廊
        │   ├── comparison.js         # V5 对比分析工作空间
        │   └── audit-console.js      # V6 审计控制台
        └── innovations/
            ├── efqp.js               # S-A Evidence-First Query Planning
            └── cpg.js                # S-C Citation Pack Generator
```

## 六个视图 (V1–V6)

| 视图 | 功能 | 状态 |
|------|------|------|
| **V1** 多模态证据浏览器 | 搜索、筛选实体/关系，查看原始文献证据链 | ✅ |
| **V2** 时间线/时期 | 按关系类型汇总、时期实体探索 | ✅ |
| **V3** 知识图谱 | D3 力导向/径向布局，置信度→大小/透明度映射 | ✅ |
| **V4** 视觉证据画廊 | TVEA 结果展示，bbox 叠加，UGE 低置信度发光提示 | ✅ |
| **V5** 对比分析 | 两实体并排比较，Venn 图，共享/独有关系 | ✅ |
| **V6** 审计控制台 | 低置信度队列，人工审核提交，日志记录 | ✅ |

## 三项创新 (已实现 ≥ 2)

| 创新 | 描述 | 状态 |
|------|------|------|
| **S-A EFQP** | Evidence-First Query Planning：α·conf + β·ev_strength + γ·diversity − δ·redundancy | ✅ |
| **S-B UGE** | Uncertainty-Guided Exploration：低置信度视觉高亮 + 探索建议 | ✅ (partial) |
| **S-C CPG** | Citation Pack Generator：一键导出 JSON/Markdown 证据包 | ✅ |

## API 端点

| 方法 | 路径 | 功能 |
|------|------|------|
| GET | `/api/graph` | 筛选后的知识图谱 (predicate/entity_type/min_confidence) |
| GET | `/api/graph/stats` | 数据集统计 + Step1 指标 |
| GET | `/api/node/{id}` | 实体详情 + 关联关系 + 视觉证据 |
| GET | `/api/evidence/{edge_id}` | 关系证据详情 (EFQP 排序) |
| GET | `/api/snippets/search?q=` | 全文搜索 (68,908 片段) |
| GET | `/api/snippet/{id}` | 单个片段详情 |
| GET | `/api/visual/{entity_id}` | 实体视觉证据 (TVEA) |
| GET | `/api/visual-snippet/{id}` | 视觉片段详情 |
| GET | `/api/compare?a=&b=` | 实体对比 (共享/独有关系) |
| GET | `/api/timeline` | 时间线/关系分组数据 |
| GET | `/api/audit/queue` | 审计队列 (低置信度项) |
| POST | `/api/audit/action` | 提交审计操作 |
| POST | `/api/citation-pack` | 生成证据包 (S-C CPG) |
| POST | `/api/log` | 交互日志 (NFR4) |

## 数据规模 (已验证)

```
835 实体    Person=589, TimePeriod=200, WorkType=10, Market=10,
            Place=10, Technique=9, Motif=4, Policy=3
475 关系    uses_technique=263, produces=169, exports_to=35,
            drives_change=6, features_motif=2
68,908 文本片段   (EUSO 提取)
18,322 视觉片段   (bbox 标注)
```

## 启动方式

### 开发模式 (登录节点)

```bash
cd /iridisfs/scratch/jc15u24/Code/Ya/reasearch2/step2_visual_analytics
bash launch_dev.sh
# SSH 隧道: ssh -L 8765:loginX001:8765 jc15u24@iridis5.soton.ac.uk
# 打开: http://localhost:8765
```

### SLURM 计算节点

```bash
cd /iridisfs/scratch/jc15u24/Code/Ya/reasearch2/step2_visual_analytics
sbatch run_step2.slurm
# 查看 step2_*.out 中的 SSH 隧道命令
```

## 设计美学

"Not a dashboard" — 以遗产文物为中心的学术美学:
- 暖色调古纸底色 (`#FAF6F0`)
- 中文内容使用宋体 (`Noto Serif SC`)
- 靛蓝 (`#3B4F8A`) + 红砖色 (`#A0452A`) + 丝线金 (`#B8860B`) 主配色
- 置信度热力编码: High=青绿, Medium=金, Low=珊瑚, Disputed=红
- 柔和 bbox 叠加 (非侵入式视觉标注)
- S-B UGE: 低置信度项目脉动发光提示

## 依赖

- Python ≥ 3.10
- FastAPI ≥ 0.104, uvicorn[standard], pydantic ≥ 2.0
- D3.js v7 (CDN)
- Noto Serif SC + Inter (Google Fonts CDN)
