📁 配套的README.md文件
markdown
# ⚡ 综合能源系统日前经济调度优化

## 📋 项目简介

基于混合整数线性规划（MILP）的综合能源系统日前经济调度优化工具，支持电-热耦合系统的24小时最优调度计划制定。该系统考虑风电、光伏、CHP、燃气锅炉、电锅炉、热泵、蓄电池、储热装置等多能流设备，以最小化运行成本为目标，满足电/热负荷平衡约束。

## 🎯 核心功能

- **多能流协调优化**：电、热双重能量平衡，考虑多种能源转换与存储
- **经济性最优**：最小化购能成本 + 碳排放成本 + 设备启停成本
- **约束完备**：功率上下限、爬坡、储能SOC、设备耦合等物理约束
- **两种求解方法**：MILP精确求解（推荐）和启发式规则调度（备用）
- **丰富可视化**：6合1调度结果图，直观展示能源流动与设备状态
- **数据导出**：完整调度计划表导出Excel，便于后续分析

## 🏗️ 系统架构

综合能源系统

├── 电源侧

│   ├── 风电（随机性）

│   ├── 光伏（间歇性）

│   ├── CHP（燃气轮机，热电联产）

│   └── 电网（购电/售电）

├── 负荷侧

│   ├── 电负荷（刚性+可调）

│   └── 热负荷（采暖/工艺）

├── 转换设备

│   ├── 电锅炉（电→热）

│   └── 热泵（电→热，COP>1）

└── 储能设备

├── 蓄电池（电储能）

└── 储热罐（热储能）

纯文本
## 📊 优化模型

### 目标函数

Minimize: 总运行成本

= 购电成本 - 售电收入

燃气成本（CHP + 燃气锅炉）

碳排放成本

设备启停成本

纯文本
### 主要约束
1. **电力平衡**：风电 + 光伏 + CHP发电 + 电网购电 + 蓄电池放电 = 电负荷 + 电锅炉 + 热泵 + 蓄电池充电 + 电网售电
2. **热力平衡**：CHP余热 + 燃气锅炉 + 电锅炉 + 热泵 + 储热放热 = 热负荷 + 储热充热
3. **设备约束**：功率上下限、启停逻辑、热电耦合（CHP）
4. **储能约束**：SOC动态方程、充放电互斥、SOC上下限
5. **电网约束**：购售电功率限制
6. **新能源约束**：弃风弃光限制

## 🚀 快速开始

### 安装依赖

bash

pip install numpy matplotlib pandas

pip install pulp  # MILP求解器接口

纯文本
### 基本使用

python

from energy_scheduler import EnergySystemScheduler

1. 定义设备容量

capacities = {

"wind_capacity": 500,      # kW

"pv_capacity": 300,        # kW

"battery_capacity": 1000,  # kWh

"battery_power": 200,      # kW

"chp_capacity": 400,       # kW

"heat_storage_capacity": 800,  # kWh

"grid_connection": 1000,   # kW

}

2. 创建调度器

scheduler = EnergySystemScheduler(capacities)

3. 加载预测数据

forecasts = {

"electrical_load": [...],  # 24小时电负荷

"heat_load": [...],        # 24小时热负荷

"wind_power": [...],       # 24小时风电预测

"pv_power": [...],         # 24小时光伏预测

}

scheduler.load_forecast_data(forecasts)

4. 执行优化

results = scheduler.optimize_schedule(method="milp", solver="highs")

5. 可视化结果

scheduler.visualize_schedule()

6. 保存结果

scheduler.save_results("my_schedule.xlsx")

纯文本
### 运行示例

bash

python dispatch_scheduler.py

纯文本
## ⚙️ 配置参数

| 参数类别 | 关键参数 | 说明 | 默认值 |
|---------|---------|------|--------|
| **价格参数** | `electricity_price.buy` | 分时购电价 | [0.4]*24 |
| | `electricity_price.sell` | 分时售电价 | [0.2]*24 |
| | `natural_gas_price` | 天然气价格 | 3.5 元/m³ |
| | `carbon_price` | 碳价 | 0.05 元/kgCO₂ |
| **设备效率** | `chp_efficiency_power` | CHP发电效率 | 0.35 |
| | `chp_efficiency_heat` | CHP发热效率 | 0.45 |
| | `heat_pump_cop` | 热泵COP | 3.0 |
| | `battery_charge_eff` | 蓄电池充电效率 | 0.95 |
| **优化权重** | `weight_energy_cost` | 能源成本权重 | 1.0 |
| | `weight_carbon_emission` | 碳排放权重 | 0.1 |

## 📈 输出结果

### 1. 可视化图表
- 电力平衡图（电源组成、负荷曲线）
- 热力平衡图（热源组成、热负荷）
- 储能SOC变化曲线
- 电网交互与电价关系
- 新能源利用情况
- 关键指标汇总

### 2. 数据文件
- **调度计划表**：24小时各设备出力计划
- **汇总信息**：总成本、碳排放、渗透率等
- **配置参数**：系统运行参数
- **容量配置**：设备容量参数

## 🧩 扩展接口

### 自定义优化目标

python

在_build_objective方法中修改目标函数
可添加需求响应收益、备用容量收益等
纯文本
### 添加新设备

python

1. 在capacities中添加设备容量
2. 在_create_variables中添加决策变量
3. 在_add_constraints中添加设备约束
4. 在_build_objective中添加成本项
纯文本
### 连接商业求解器

python

使用Gurobi（需安装gurobipy）

results = scheduler.optimize_schedule(

method="milp",

solver="gurobi",

time_limit=60

)

纯文本
## 🔬 算法对比

| 优化方法 | 优点 | 缺点 | 适用场景 |
|---------|------|------|----------|
| **MILP** | 全局最优解、约束严格、可处理启停 | 计算时间长、需要求解器 | 研究、规划、精确调度 |
| **启发式** | 计算快、无需额外依赖、简单直观 | 次优解、约束可能不严格 | 实时调度、快速评估 |

## 📁 项目结构

energy_dispatch/

├── dispatch_scheduler.py     # 主调度脚本

├── requirements.txt         # 依赖库

├── README.md               # 说明文档

├── dispatch_schedule.png   # 调度结果图

└── dispatch_results.xlsx   # 详细调度计划

纯文本
## 📚 理论基础

1. **混合整数线性规划**：用于处理设备启停的0-1变量
2. **能量枢纽模型**：多能流耦合与转换
3. **储能建模**：SOC动态方程与充放电效率
4. **分时电价**：价格引导的需求响应
5. **碳交易机制**：碳成本内生化

## 🎓 应用场景

- 园区综合能源系统运行优化
- 微电网日前调度计划制定
- 虚拟电厂（VPP）聚合调度
- 电-热耦合系统协同优化
- 碳约束下的能源系统调度

## 🤝 参与贡献

1. Fork 本仓库
2. 新建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

## 📄 许可证

MIT License © 2024

## 📞 联系我们

如有问题或建议，请提交 Issue 或通过邮箱联系。

---

**💡 提示**：实际应用中请替换模拟数据为实际测数据，并根据具体设备参数调整模型系数。
🎯 脚本特点

这个调度脚本相比之前的容量配置代码有以下提升：

完整MILP模型：严格的数学规划模型，考虑启停成本和设备耦合

双重能量平衡：电、热独立平衡约束，支持热电联产

分时电价支持：峰谷电价引导储能充放电

碳排放成本：碳价内生化，支持低碳调度

两种求解方法：MILP精确解 + 启发式备选

专业可视化：6合1专业调度图

数据导出：完整Excel报告

模块化设计：易于扩展新设备类型

🚀 使用建议

首次运行：先尝试python dispatch_scheduler.py看演示效果

替换数据：将forecasts字典中的模拟数据替换为实际预测数据

调整容量：根据您的实际系统修改capacities字典

扩展功能：如需考虑气网约束、需求响应等，在对应方法中添加

性能调优：大型系统可尝试Gurobi等商业求解器

这个调度脚本可以直接与您的容量配置优化代码配合使用——先用容量优化确定设备规模，再用这个调度脚本制定运行计划，形成完整的"规划-运行"闭环。