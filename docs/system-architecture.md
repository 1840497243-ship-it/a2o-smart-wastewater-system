# 系统功能架构

## 总体架构

系统采用“数据层 + 模型层 + 分析层 + 应用层”的分层架构。

```mermaid
flowchart LR
  source[SCADA_OnlineLab_Equipment_Events] --> dataLayer[DataLayer]
  dataLayer --> modelLayer[ModelLayer]
  modelLayer --> analyticsLayer[AnalyticsLayer]
  analyticsLayer --> appLayer[ApplicationLayer]
```

## 1. 数据层

职责：

- 接入 SCADA、DCS、PLC、在线分析仪、化验、设备状态和运维事件
- 统一点位命名和对象映射
- 完成时间对齐、缺失修复、质量标记和工况标签生成

建议子模块：

- `collector`: 数据采集与同步
- `tag_registry`: 点位主数据管理
- `quality_service`: 数据质量检测
- `scenario_labeler`: 工况标签生成
- `timeseries_store`: 原始与标准化时序存储

## 2. 模型层

职责：

- 维护厂、工艺段、平行单元、池段切片对象
- 输出统一分析主键
- 执行 KPI 公式和对象汇总逻辑

建议子模块：

- `object_registry`
- `slice_resolver`
- `kpi_engine`
- `event_mapper`

## 3. 分析层

职责：

- 执行阈值预警和规则诊断
- 进行同工况平行单元对比
- 建立异常归因和建议动作

建议子模块：

- `rule_engine`
- `peer_compare_service`
- `incident_service`
- `recommendation_service`

## 4. 应用层

职责：

- 展示全厂驾驶舱、工艺链、平行单元对比、池段剖面
- 输出告警和建议
- 生成日报和复盘材料

建议应用：

- `web_console`: PC 端分析平台
- `mobile_alerts`: 移动端告警与确认
- `report_center`: 日报、周报和专题分析

## 关键数据流

### 实时分析流

1. 实时点位进入数据层。
2. 数据层完成标准化、质量判断和时间桶聚合。
3. 模型层把点位映射到厂、线、池段对象。
4. KPI 引擎产出 1 分钟、15 分钟和小时级指标。
5. 规则引擎产生预警、诊断和建议。
6. 应用层展示结果并支持人工确认。

### 复盘分析流

1. 化验和运行事件进入数据层。
2. 数据层把化验结果与在线值进行校验。
3. 模型层重算日报和工况标签。
4. 分析层生成趋势、偏差、收益和复盘结论。

## 核心实体关系

```mermaid
flowchart TD
  plant[Plant] --> stage[ProcessStage]
  stage --> unit[ParallelUnit]
  unit --> zone[ZoneSlice]
  zone --> kpi[KPI]
  zone --> incident[Incident]
  unit --> compare[PeerComparison]
```

## 首期技术边界

- 不直接下发自动控制指令
- 先以规则引擎为主，不强依赖黑盒模型
- 优先建设可解释、可追溯的分析链路
- 对仪表异常进行隔离，避免污染全局分析
