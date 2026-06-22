"""
综合能源系统日前经济调度优化
基于混合整数线性规划（MILP）实现
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl
from typing import Dict, List, Tuple, Optional
import json
from datetime import datetime, timedelta
import logging
import sys

# 设置中文显示
plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class EnergySystemScheduler:
    """综合能源系统日前调度优化器"""
    
    def __init__(self, capacities: Dict, config: Optional[Dict] = None):
        """
        初始化调度器
        
        参数:
        capacities: 设备容量配置 (kW或kWh)
        config: 系统配置参数
        """
        self.capacities = capacities
        
        if config is None:
            config = self.default_config()
        self.config = config
        
        # 验证容量配置
        self._validate_capacities()
        
        # 初始化时间参数
        self.time_steps = 24  # 24小时调度
        self.time_indices = list(range(self.time_steps))
        
        # 初始化数据和变量
        self.forecasts = None
        self.results = None
        self.schedule = None
        
    def default_config(self) -> Dict:
        """返回默认调度配置"""
        return {
            # 价格参数 (元/kWh)
            "electricity_price": {
                "buy": [0.4] * 24,  # 购电价，可设置分时电价
                "sell": [0.2] * 24,  # 售电价
            },
            "natural_gas_price": 3.5,  # 天然气价格 元/m³
            "carbon_price": 0.05,  # 碳价 元/kgCO₂
            
            # 设备运行参数
            "chp_efficiency_power": 0.35,  # CHP发电效率
            "chp_efficiency_heat": 0.45,   # CHP发热效率
            "gas_boiler_efficiency": 0.9,  # 燃气锅炉效率
            "electric_boiler_efficiency": 0.95,  # 电锅炉效率
            "heat_pump_cop": 3.0,  # 热泵COP
            "battery_charge_eff": 0.95,  # 蓄电池充电效率
            "battery_discharge_eff": 0.95,  # 蓄电池放电效率
            "battery_energy_max": 0.9,  # 蓄电池最大SOC
            "battery_energy_min": 0.1,  # 蓄电池最小SOC
            "heat_storage_charge_eff": 0.9,  # 储热装置充热效率
            "heat_storage_discharge_eff": 0.9,  # 储热装置放热效率
            "heat_storage_loss_rate": 0.01,  # 储热自损率 每小时
            
            # 电网交互限制
            "grid_power_max": 1000,  # 最大购电功率 kW
            "grid_sell_max": 500,    # 最大售电功率 kW
            
            # 启停成本
            "chp_startup_cost": 50,  # CHP启动成本 元
            "gas_boiler_startup_cost": 10,  # 燃气锅炉启动成本
            "electric_boiler_startup_cost": 5,  # 电锅炉启动成本
            
            # 排放系数
            "grid_emission_factor": 0.8,  # 电网碳排放因子 kgCO₂/kWh
            "natural_gas_emission_factor": 2.0,  # 天然气碳排放因子 kgCO₂/m³
            
            # 优化权重
            "weight_energy_cost": 1.0,  # 能源成本权重
            "weight_carbon_emission": 0.1,  # 碳排放权重
            "weight_startup_cost": 1.0,  # 启停成本权重
        }
    
    def _validate_capacities(self):
        """验证容量配置"""
        required_keys = [
            "wind_capacity", "pv_capacity", "battery_capacity", 
            "battery_power", "chp_capacity", "gas_boiler_capacity",
            "electric_boiler_capacity", "heat_pump_capacity", 
            "heat_storage_capacity", "grid_connection"
        ]
        
        for key in required_keys:
            if key not in self.capacities:
                logger.warning(f"容量配置中缺少{key}，将使用默认值0")
                self.capacities[key] = 0.0
    
    def load_forecast_data(self, forecasts: Dict):
        """
        加载预测数据
        
        参数:
        forecasts: 预测数据字典，包含负荷、新能源出力预测
        """
        required_forecasts = ["electrical_load", "heat_load", "wind_power", "pv_power"]
        
        for key in required_forecasts:
            if key not in forecasts:
                raise ValueError(f"预测数据缺少{key}")
            
            if len(forecasts[key]) != self.time_steps:
                raise ValueError(f"{key}预测数据长度应为{self.time_steps}")
        
        self.forecasts = forecasts
        
        # 设置默认价格曲线（如果未提供）
        if "electricity_price_buy" not in forecasts:
            # 模拟峰谷分时电价
            peak_hours = list(range(8, 12)) + list(range(18, 22))
            flat_hours = list(range(12, 18)) + list(range(22, 24))
            valley_hours = list(range(0, 8))
            
            price_buy = [0.3] * 24
            for hour in peak_hours:
                price_buy[hour] = 0.8
            for hour in flat_hours:
                price_buy[hour] = 0.5
            
            forecasts["electricity_price_buy"] = price_buy
            forecasts["electricity_price_sell"] = [p * 0.5 for p in price_buy]
        
        logger.info("预测数据加载成功")
    
    def optimize_schedule(self, method: str = "milp", **kwargs):
        """
        执行优化调度
        
        参数:
        method: 优化方法，可选'milp'(混合整数规划)或'heuristic'(启发式)
        
        返回:
        优化结果字典
        """
        if self.forecasts is None:
            raise ValueError("请先加载预测数据")
        
        if method == "milp":
            return self._optimize_milp(**kwargs)
        elif method == "heuristic":
            return self._optimize_heuristic(**kwargs)
        else:
            raise ValueError(f"不支持的优化方法: {method}")
    
    def _optimize_milp(self, solver: str = "highs", time_limit: int = 60) -> Dict:
        """
        使用混合整数线性规划求解
        
        参数:
        solver: 求解器，可选'highs'(免费)或'gurobi'(商业)
        time_limit: 求解时间限制(秒)
        """
        try:
            import pulp
        except ImportError:
            logger.error("请先安装PuLP库: pip install pulp")
            return self._optimize_heuristic()
        
        # 创建问题
        prob = pulp.LpProblem("Integrated_Energy_System_Dispatch", pulp.LpMinimize)
        
        # 1. 定义决策变量
        logger.info("定义决策变量...")
        variables = self._create_variables(pulp)
        
        # 2. 定义目标函数
        logger.info("构建目标函数...")
        objective = self._build_objective(variables, pulp)
        prob += objective
        
        # 3. 添加约束
        logger.info("添加约束条件...")
        self._add_constraints(prob, variables, pulp)
        
        # 4. 求解
        logger.info(f"开始求解，使用求解器: {solver}...")
        
        if solver == "highs":
            # 使用HiGHS求解器
            solver_obj = pulp.getSolver('PULP_CBC_CMD', timeLimit=time_limit, msg=True)
        elif solver == "gurobi":
            try:
                solver_obj = pulp.GUROBI_CMD(timeLimit=time_limit, msg=True)
            except:
                logger.warning("Gurobi不可用，使用CBC求解器")
                solver_obj = pulp.getSolver('PULP_CBC_CMD', timeLimit=time_limit, msg=True)
        else:
            solver_obj = pulp.getSolver('PULP_CBC_CMD', timeLimit=time_limit, msg=True)
        
        prob.solve(solver_obj)
        
        # 5. 解析结果
        logger.info(f"求解状态: {pulp.LpStatus[prob.status]}")
        logger.info(f"目标函数值: {pulp.value(prob.objective):.2f} 元")
        
        if prob.status != pulp.LpStatusOptimal:
            logger.warning("未找到最优解，使用启发式方法作为备选")
            return self._optimize_heuristic()
        
        # 提取结果
        self.results = self._extract_results(variables, pulp)
        self.schedule = self._create_schedule_table(self.results)
        
        return self.results
    
    def _create_variables(self, pulp) -> Dict:
        """创建决策变量"""
        T = self.time_steps
        
        # 连续变量
        vars_dict = {
            # 电网交互
            "grid_buy": pulp.LpVariable.dicts("grid_buy", range(T), lowBound=0, upBound=self.capacities["grid_connection"]),
            "grid_sell": pulp.LpVariable.dicts("grid_sell", range(T), lowBound=0, upBound=min(self.capacities["grid_connection"], self.config["grid_sell_max"])),
            
            # CHP
            "chp_power": pulp.LpVariable.dicts("chp_power", range(T), lowBound=0, upBound=self.capacities["chp_capacity"]),
            "chp_heat": pulp.LpVariable.dicts("chp_heat", range(T), lowBound=0),
            
            # 燃气锅炉
            "gas_boiler_heat": pulp.LpVariable.dicts("gas_boiler_heat", range(T), lowBound=0, upBound=self.capacities["gas_boiler_capacity"]),
            
            # 电锅炉
            "electric_boiler_power": pulp.LpVariable.dicts("electric_boiler_power", range(T), lowBound=0, upBound=self.capacities["electric_boiler_capacity"]),
            "electric_boiler_heat": pulp.LpVariable.dicts("electric_boiler_heat", range(T), lowBound=0),
            
            # 热泵
            "heat_pump_power": pulp.LpVariable.dicts("heat_pump_power", range(T), lowBound=0, upBound=self.capacities["heat_pump_capacity"]),
            "heat_pump_heat": pulp.LpVariable.dicts("heat_pump_heat", range(T), lowBound=0),
            
            # 蓄电池
            "battery_charge": pulp.LpVariable.dicts("battery_charge", range(T), lowBound=0, upBound=self.capacities["battery_power"]),
            "battery_discharge": pulp.LpVariable.dicts("battery_discharge", range(T), lowBound=0, upBound=self.capacities["battery_power"]),
            "battery_soc": pulp.LpVariable.dicts("battery_soc", range(T), 
                                                lowBound=self.config["battery_energy_min"] * self.capacities["battery_capacity"],
                                                upBound=self.config["battery_energy_max"] * self.capacities["battery_capacity"]),
            
            # 储热装置
            "heat_storage_charge": pulp.LpVariable.dicts("heat_storage_charge", range(T), lowBound=0),
            "heat_storage_discharge": pulp.LpVariable.dicts("heat_storage_discharge", range(T), lowBound=0),
            "heat_storage_soc": pulp.LpVariable.dicts("heat_storage_soc", range(T), lowBound=0, upBound=self.capacities["heat_storage_capacity"]),
            
            # 弃电
            "wind_curtailment": pulp.LpVariable.dicts("wind_curtailment", range(T), lowBound=0),
            "pv_curtailment": pulp.LpVariable.dicts("pv_curtailment", range(T), lowBound=0),
            
            # 碳排放
            "carbon_emission": pulp.LpVariable.dicts("carbon_emission", range(T), lowBound=0),
        }
        
        # 0-1变量 (设备启停)
        if self.capacities["chp_capacity"] > 0:
            vars_dict["chp_on"] = pulp.LpVariable.dicts("chp_on", range(T), cat='Binary')
        
        if self.capacities["gas_boiler_capacity"] > 0:
            vars_dict["gas_boiler_on"] = pulp.LpVariable.dicts("gas_boiler_on", range(T), cat='Binary')
        
        if self.capacities["electric_boiler_capacity"] > 0:
            vars_dict["electric_boiler_on"] = pulp.LpVariable.dicts("electric_boiler_on", range(T), cat='Binary')
        
        return vars_dict
    
    def _build_objective(self, variables: Dict, pulp) -> pulp.LpAffineExpression:
        """构建目标函数: 最小化总成本"""
        T = self.time_steps
        objective = pulp.LpAffineExpression()
        
        # 1. 能源成本
        for t in range(T):
            # 购电成本
            if "electricity_price_buy" in self.forecasts:
                price = self.forecasts["electricity_price_buy"][t]
            else:
                price = self.config["electricity_price"]["buy"][t]
            
            objective += price * variables["grid_buy"][t]
            
            # 售电收入（负成本）
            if "electricity_price_sell" in self.forecasts:
                price_sell = self.forecasts["electricity_price_sell"][t]
            else:
                price_sell = self.config["electricity_price"]["sell"][t]
            
            objective -= price_sell * variables["grid_sell"][t]
            
            # 燃气成本
            if self.capacities["chp_capacity"] > 0:
                # CHP燃气消耗
                gas_chp = variables["chp_power"][t] / self.config["chp_efficiency_power"]
                objective += gas_chp * self.config["natural_gas_price"]
            
            if self.capacities["gas_boiler_capacity"] > 0:
                # 燃气锅炉燃气消耗
                gas_boiler = variables["gas_boiler_heat"][t] / self.config["gas_boiler_efficiency"]
                objective += gas_boiler * self.config["natural_gas_price"]
            
            # 碳排放成本
            objective += variables["carbon_emission"][t] * self.config["carbon_price"] * self.config["weight_carbon_emission"]
        
        # 2. 启停成本
        for t in range(T):
            if t == 0:
                continue
                
            if "chp_on" in variables:
                # CHP启动成本
                startup = pulp.lpSum(variables["chp_on"][t] - variables["chp_on"][t-1])
                objective += pulp.lpMax(startup, 0) * self.config["chp_startup_cost"] * self.config["weight_startup_cost"]
            
            if "gas_boiler_on" in variables:
                # 燃气锅炉启动成本
                startup = pulp.lpSum(variables["gas_boiler_on"][t] - variables["gas_boiler_on"][t-1])
                objective += pulp.lpMax(startup, 0) * self.config["gas_boiler_startup_cost"] * self.config["weight_startup_cost"]
        
        return objective
    
    def _add_constraints(self, prob, variables: Dict, pulp):
        """添加约束条件"""
        T = self.time_steps
        
        for t in range(T):
            # 1. 功率平衡约束
            # 电力平衡
            power_supply = pulp.lpSum([
                self.forecasts["wind_power"][t] - variables["wind_curtailment"][t],
                self.forecasts["pv_power"][t] - variables["pv_curtailment"][t],
                variables["chp_power"][t],
                variables["grid_buy"][t] - variables["grid_sell"][t],
                variables["battery_discharge"][t] - variables["battery_charge"][t]
            ])
            
            power_demand = pulp.lpSum([
                self.forecasts["electrical_load"][t],
                variables["electric_boiler_power"][t],
                variables["heat_pump_power"][t]
            ])
            
            prob += power_supply == power_demand, f"power_balance_{t}"
            
            # 热量平衡
            heat_supply = pulp.lpSum([
                variables["chp_heat"][t],
                variables["gas_boiler_heat"][t],
                variables["electric_boiler_heat"][t],
                variables["heat_pump_heat"][t],
                variables["heat_storage_discharge"][t] - variables["heat_storage_charge"][t]
            ])
            
            prob += heat_supply == self.forecasts["heat_load"][t], f"heat_balance_{t}"
            
            # 2. 设备运行约束
            # CHP热电耦合约束
            if self.capacities["chp_capacity"] > 0:
                prob += variables["chp_heat"][t] == variables["chp_power"][t] * \
                       (self.config["chp_efficiency_heat"] / self.config["chp_efficiency_power"]), f"chp_coupling_{t}"
                
                # CHP启停约束
                prob += variables["chp_power"][t] <= variables["chp_on"][t] * self.capacities["chp_capacity"], f"chp_on_off_{t}"
            
            # 电锅炉效率约束
            if self.capacities["electric_boiler_capacity"] > 0:
                prob += variables["electric_boiler_heat"][t] == variables["electric_boiler_power"][t] * \
                       self.config["electric_boiler_efficiency"], f"electric_boiler_eff_{t}"
                
                prob += variables["electric_boiler_power"][t] <= variables["electric_boiler_on"][t] * \
                       self.capacities["electric_boiler_capacity"], f"electric_boiler_on_off_{t}"
            
            # 热泵效率约束
            if self.capacities["heat_pump_capacity"] > 0:
                prob += variables["heat_pump_heat"][t] == variables["heat_pump_power"][t] * \
                       self.config["heat_pump_cop"], f"heat_pump_cop_{t}"
            
            # 燃气锅炉启停约束
            if self.capacities["gas_boiler_capacity"] > 0:
                prob += variables["gas_boiler_heat"][t] <= variables["gas_boiler_on"][t] * \
                       self.capacities["gas_boiler_capacity"], f"gas_boiler_on_off_{t}"
            
            # 3. 储能系统约束
            # 蓄电池SOC动态
            if t == 0:
                # 初始SOC设为50%
                initial_soc = 0.5 * self.capacities["battery_capacity"]
                prob += variables["battery_soc"][t] == initial_soc - \
                       variables["battery_discharge"][t] / self.config["battery_discharge_eff"] + \
                       variables["battery_charge"][t] * self.config["battery_charge_eff"], f"battery_soc_init_{t}"
            else:
                prob += variables["battery_soc"][t] == variables["battery_soc"][t-1] - \
                       variables["battery_discharge"][t] / self.config["battery_discharge_eff"] + \
                       variables["battery_charge"][t] * self.config["battery_charge_eff"], f"battery_soc_dyn_{t}"
            
            # 蓄电池不能同时充放电
            prob += variables["battery_charge"][t] <= self.capacities["battery_power"] * (1 - variables["battery_discharge"][t] / 1e6), f"battery_exclusive_{t}"
            
            # 储热装置SOC动态
            if t == 0:
                # 初始SOC设为50%
                initial_heat_soc = 0.5 * self.capacities["heat_storage_capacity"]
                prob += variables["heat_storage_soc"][t] == initial_heat_soc * \
                       (1 - self.config["heat_storage_loss_rate"]) - \
                       variables["heat_storage_discharge"][t] / self.config["heat_storage_discharge_eff"] + \
                       variables["heat_storage_charge"][t] * self.config["heat_storage_charge_eff"], f"heat_storage_soc_init_{t}"
            else:
                prob += variables["heat_storage_soc"][t] == variables["heat_storage_soc"][t-1] * \
                       (1 - self.config["heat_storage_loss_rate"]) - \
                       variables["heat_storage_discharge"][t] / self.config["heat_storage_discharge_eff"] + \
                       variables["heat_storage_charge"][t] * self.config["heat_storage_charge_eff"], f"heat_storage_soc_dyn_{t}"
            
            # 4. 新能源弃电约束
            prob += variables["wind_curtailment"][t] <= self.forecasts["wind_power"][t], f"wind_curtailment_limit_{t}"
            prob += variables["pv_curtailment"][t] <= self.forecasts["pv_power"][t], f"pv_curtailment_limit_{t}"
            
            # 5. 碳排放计算
            grid_emission = variables["grid_buy"][t] * self.config["grid_emission_factor"]
            
            if self.capacities["chp_capacity"] > 0:
                gas_chp = variables["chp_power"][t] / self.config["chp_efficiency_power"]
                chp_emission = gas_chp * self.config["natural_gas_emission_factor"]
            else:
                chp_emission = 0
            
            if self.capacities["gas_boiler_capacity"] > 0:
                gas_boiler = variables["gas_boiler_heat"][t] / self.config["gas_boiler_efficiency"]
                boiler_emission = gas_boiler * self.config["natural_gas_emission_factor"]
            else:
                boiler_emission = 0
            
            prob += variables["carbon_emission"][t] == grid_emission + chp_emission + boiler_emission, f"carbon_calc_{t}"
        
        # 终端SOC约束（可选）
        # prob += variables["battery_soc"][T-1] >= 0.5 * self.capacities["battery_capacity"], "battery_soc_terminal"
        # prob += variables["heat_storage_soc"][T-1] >= 0.5 * self.capacities["heat_storage_capacity"], "heat_storage_soc_terminal"
    
    def _extract_results(self, variables: Dict, pulp) -> Dict:
        """提取求解结果"""
        T = self.time_steps
        results = {}
        
        for var_name, var_dict in variables.items():
            if isinstance(var_dict, dict):
                results[var_name] = [pulp.value(var_dict[t]) for t in range(T)]
            else:
                results[var_name] = pulp.value(var_dict)
        
        # 计算汇总指标
        results["summary"] = self._calculate_summary(results)
        
        return results
    
    def _calculate_summary(self, results: Dict) -> Dict:
        """计算汇总指标"""
        summary = {}
        T = self.time_steps
        
        # 总成本
        energy_cost = 0
        for t in range(T):
            # 购电成本
            buy_price = self.forecasts.get("electricity_price_buy", 
                                          self.config["electricity_price"]["buy"])[t]
            energy_cost += buy_price * results["grid_buy"][t]
            
            # 售电收入
            sell_price = self.forecasts.get("electricity_price_sell", 
                                           self.config["electricity_price"]["sell"])[t]
            energy_cost -= sell_price * results["grid_sell"][t]
            
            # 燃气成本
            if self.capacities["chp_capacity"] > 0:
                gas_chp = results["chp_power"][t] / self.config["chp_efficiency_power"]
                energy_cost += gas_chp * self.config["natural_gas_price"]
            
            if self.capacities["gas_boiler_capacity"] > 0:
                gas_boiler = results["gas_boiler_heat"][t] / self.config["gas_boiler_efficiency"]
                energy_cost += gas_boiler * self.config["natural_gas_price"]
        
        summary["total_energy_cost"] = energy_cost
        summary["total_carbon_emission"] = sum(results["carbon_emission"])
        summary["total_carbon_cost"] = summary["total_carbon_emission"] * self.config["carbon_price"]
        summary["total_cost"] = energy_cost + summary["total_carbon_cost"]
        
        # 能源统计
        summary["total_wind_gen"] = sum(self.forecasts["wind_power"]) - sum(results["wind_curtailment"])
        summary["total_pv_gen"] = sum(self.forecasts["pv_power"]) - sum(results["pv_curtailment"])
        summary["total_chp_gen"] = sum(results["chp_power"]) if "chp_power" in results else 0
        summary["total_grid_purchase"] = sum(results["grid_buy"])
        summary["total_grid_sell"] = sum(results["grid_sell"])
        summary["total_battery_charge"] = sum(results["battery_charge"])
        summary["total_battery_discharge"] = sum(results["battery_discharge"])
        
        # 弃电率
        total_renewable = sum(self.forecasts["wind_power"]) + sum(self.forecasts["pv_power"])
        total_curtailment = sum(results["wind_curtailment"]) + sum(results["pv_curtailment"])
        summary["curtailment_rate"] = total_curtailment / total_renewable if total_renewable > 0 else 0
        
        # 可再生能源渗透率
        total_load = sum(self.forecasts["electrical_load"])
        renewable_supply = summary["total_wind_gen"] + summary["total_pv_gen"]
        summary["renewable_penetration"] = renewable_supply / total_load if total_load > 0 else 0
        
        return summary
    
    def _create_schedule_table(self, results: Dict) -> pd.DataFrame:
        """创建调度计划表"""
        schedule_data = {}
        T = self.time_steps
        
        # 电力侧
        schedule_data["时刻"] = list(range(1, T+1))
        schedule_data["电负荷(kW)"] = self.forecasts["electrical_load"]
        schedule_data["风电(kW)"] = [self.forecasts["wind_power"][t] - results["wind_curtailment"][t] for t in range(T)]
        schedule_data["光伏(kW)"] = [self.forecasts["pv_power"][t] - results["pv_curtailment"][t] for t in range(T)]
        schedule_data["CHP发电(kW)"] = results.get("chp_power", [0]*T)
        schedule_data["电网购电(kW)"] = results["grid_buy"]
        schedule_data["电网售电(kW)"] = results["grid_sell"]
        schedule_data["蓄电池充电(kW)"] = results["battery_charge"]
        schedule_data["蓄电池放电(kW)"] = results["battery_discharge"]
        schedule_data["蓄电池SOC(kWh)"] = results["battery_soc"]
        
        # 热力侧
        schedule_data["热负荷(kW)"] = self.forecasts["heat_load"]
        schedule_data["CHP供热(kW)"] = results.get("chp_heat", [0]*T)
        schedule_data["燃气锅炉(kW)"] = results.get("gas_boiler_heat", [0]*T)
        schedule_data["电锅炉(kW)"] = results.get("electric_boiler_heat", [0]*T)
        schedule_data["热泵供热(kW)"] = results.get("heat_pump_heat", [0]*T)
        schedule_data["储热装置充热(kW)"] = results["heat_storage_charge"]
        schedule_data["储热装置放热(kW)"] = results["heat_storage_discharge"]
        schedule_data["储热SOC(kWh)"] = results["heat_storage_soc"]
        
        # 弃电
        schedule_data["弃风(kW)"] = results["wind_curtailment"]
        schedule_data["弃光(kW)"] = results["pv_curtailment"]
        
        # 碳排放
        schedule_data["碳排放(kgCO2)"] = results["carbon_emission"]
        
        # 价格
        if "electricity_price_buy" in self.forecasts:
            schedule_data["购电价(元/kWh)"] = self.forecasts["electricity_price_buy"]
            schedule_data["售电价(元/kWh)"] = self.forecasts["electricity_price_sell"]
        
        df = pd.DataFrame(schedule_data)
        return df
    
    def _optimize_heuristic(self, **kwargs) -> Dict:
        """
        启发式调度（当MILP不可用时使用）
        使用简单的规则：优先使用新能源，然后使用储能，最后使用CHP和电网
        """
        logger.warning("使用启发式方法进行调度")
        
        T = self.time_steps
        results = {}
        
        # 初始化结果数组
        for key in ["grid_buy", "grid_sell", "battery_charge", "battery_discharge", 
                   "wind_curtailment", "pv_curtailment", "carbon_emission"]:
            results[key] = [0.0] * T
        
        # 这里实现一个简单的启发式规则
        # 实际应用中应该根据具体需求实现更复杂的逻辑
        battery_soc = 0.5 * self.capacities["battery_capacity"]
        heat_storage_soc = 0.5 * self.capacities["heat_storage_capacity"]
        
        for t in range(T):
            # 获取当前时刻数据
            wind_gen = self.forecasts["wind_power"][t]
            pv_gen = self.forecasts["pv_power"][t]
            load_e = self.forecasts["electrical_load"][t]
            load_h = self.forecasts["heat_load"][t]
            
            # 计算净负荷
            net_load = load_e - wind_gen - pv_gen
            
            # 简单的充放电策略
            if net_load < 0:  # 新能源过剩
                # 给蓄电池充电
                charge_power = min(-net_load, self.capacities["battery_power"],
                                 (self.capacities["battery_capacity"] * 0.9 - battery_soc) / self.config["battery_charge_eff"])
                results["battery_charge"][t] = charge_power
                battery_soc += charge_power * self.config["battery_charge_eff"]
                net_load += charge_power
                
                # 如果还有过剩，弃电
                if net_load < 0:
                    results["wind_curtailment"][t] = min(-net_load, wind_gen)
                    results["pv_curtailment"][t] = -net_load - results["wind_curtailment"][t]
            
            else:  # 新能源不足
                # 蓄电池放电
                discharge_power = min(net_load, self.capacities["battery_power"],
                                     (battery_soc - self.capacities["battery_capacity"] * 0.1) * self.config["battery_discharge_eff"])
                results["battery_discharge"][t] = discharge_power
                battery_soc -= discharge_power / self.config["battery_discharge_eff"]
                net_load -= discharge_power
                
                # 如果还有缺额，从电网购电
                if net_load > 0:
                    results["grid_buy"][t] = min(net_load, self.capacities["grid_connection"])
            
            # 简单的热平衡（这里简化为用电锅炉）
            if self.capacities["electric_boiler_capacity"] > 0:
                heat_power = min(load_h, self.capacities["electric_boiler_capacity"])
                results["grid_buy"][t] += heat_power / self.config["electric_boiler_efficiency"]
            
            # 计算碳排放
            results["carbon_emission"][t] = results["grid_buy"][t] * self.config["grid_emission_factor"]
        
        # 计算汇总指标
        results["summary"] = self._calculate_summary(results)
        self.results = results
        self.schedule = self._create_schedule_table(results)
        
        return results
    
    def visualize_schedule(self, save_path: str = None):
        """可视化调度结果"""
        if self.results is None or self.schedule is None:
            raise ValueError("请先执行优化调度")
        
        fig, axes = plt.subplots(3, 2, figsize=(15, 12))
        fig.suptitle('综合能源系统日前调度优化结果', fontsize=16, fontweight='bold')
        
        T = self.time_steps
        hours = list(range(1, T+1))
        
        # 1. 电力平衡图
        ax = axes[0, 0]
        
        # 计算各电源贡献
        wind_used = [self.forecasts["wind_power"][t] - self.results["wind_curtailment"][t] for t in range(T)]
        pv_used = [self.forecasts["pv_power"][t] - self.results["pv_curtailment"][t] for t in range(T)]
        chp_power = self.results.get("chp_power", [0]*T)
        battery_discharge = self.results["battery_discharge"]
        grid_buy = self.results["grid_buy"]
        grid_sell = [-x for x in self.results["grid_sell"]]  # 售电为负
        
        # 堆叠图
        ax.stackplot(hours, wind_used, pv_used, chp_power, battery_discharge, grid_buy,
                     labels=['风电', '光伏', 'CHP', '蓄电池', '电网购电'], 
                     colors=['#4CAF50', '#FFC107', '#2196F3', '#9C27B0', '#FF9800'], alpha=0.8)
        
        # 电网售电
        ax.plot(hours, grid_sell, 'r--', linewidth=2, label='电网售电')
        
        # 电负荷
        ax.plot(hours, self.forecasts["electrical_load"], 'k-', linewidth=3, label='电负荷')
        
        ax.set_xlabel('时刻 (h)')
        ax.set_ylabel('功率 (kW)')
        ax.set_title('电力平衡')
        ax.legend(loc='upper left', bbox_to_anchor=(1.05, 1))
        ax.grid(True, alpha=0.3)
        ax.set_xlim(1, 24)
        
        # 2. 热力平衡图
        ax = axes[0, 1]
        
        chp_heat = self.results.get("chp_heat", [0]*T)
        gas_boiler = self.results.get("gas_boiler_heat", [0]*T)
        electric_boiler = self.results.get("electric_boiler_heat", [0]*T)
        heat_pump = self.results.get("heat_pump_heat", [0]*T)
        heat_storage_discharge = self.results["heat_storage_discharge"]
        heat_storage_charge = [-x for x in self.results["heat_storage_charge"]]  # 储热为负
        
        ax.stackplot(hours, chp_heat, gas_boiler, electric_boiler, heat_pump, heat_storage_discharge,
                     labels=['CHP', '燃气锅炉', '电锅炉', '热泵', '储热放热'],
                     colors=['#2196F3', '#F44336', '#FF9800', '#4CAF50', '#9C27B0'], alpha=0.8)
        
        ax.plot(hours, heat_storage_charge, 'b--', linewidth=2, label='储热充热')
        ax.plot(hours, self.forecasts["heat_load"], 'k-', linewidth=3, label='热负荷')
        
        ax.set_xlabel('时刻 (h)')
        ax.set_ylabel('热功率 (kW)')
        ax.set_title('热力平衡')
        ax.legend(loc='upper left', bbox_to_anchor=(1.05, 1))
        ax.grid(True, alpha=0.3)
        ax.set_xlim(1, 24)
        
        # 3. 储能SOC曲线
        ax = axes[1, 0]
        
        battery_soc = self.results["battery_soc"]
        battery_capacity = self.capacities["battery_capacity"]
        heat_storage_soc = self.results["heat_storage_soc"]
        heat_storage_capacity = self.capacities["heat_storage_capacity"]
        
        ax.plot(hours, battery_soc, 'b-', linewidth=2, label='蓄电池SOC')
        ax.fill_between(hours, 0, battery_soc, alpha=0.3, color='blue')
        ax.plot(hours, [battery_capacity]*T, 'b--', alpha=0.5, label='蓄电池容量')
        
        ax2 = ax.twinx()
        ax2.plot(hours, heat_storage_soc, 'r-', linewidth=2, label='储热SOC')
        ax2.fill_between(hours, 0, heat_storage_soc, alpha=0.3, color='red')
        ax2.plot(hours, [heat_storage_capacity]*T, 'r--', alpha=0.5, label='储热容量')
        
        ax.set_xlabel('时刻 (h)')
        ax.set_ylabel('蓄电池SOC (kWh)', color='b')
        ax2.set_ylabel('储热SOC (kWh)', color='r')
        ax.set_title('储能设备SOC变化')
        ax.grid(True, alpha=0.3)
        ax.set_xlim(1, 24)
        
        # 合并图例
        lines1, labels1 = ax.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax.legend(lines1 + lines2, labels1 + labels2, loc='upper left', bbox_to_anchor=(1.05, 1))
        
        # 4. 电价与购售电
        ax = axes[1, 1]
        
        if "electricity_price_buy" in self.forecasts:
            price_buy = self.forecasts["electricity_price_buy"]
            price_sell = self.forecasts["electricity_price_sell"]
        else:
            price_buy = self.config["electricity_price"]["buy"]
            price_sell = self.config["electricity_price"]["sell"]
        
        ax.bar(hours, self.results["grid_buy"], alpha=0.7, label='电网购电', color='orange')
        ax.bar(hours, [-x for x in self.results["grid_sell"]], alpha=0.7, label='电网售电', color='green')
        
        ax2 = ax.twinx()
        ax2.plot(hours, price_buy, 'r-', linewidth=2, label='购电价')
        ax2.plot(hours, price_sell, 'b-', linewidth=2, label='售电价')
        
        ax.set_xlabel('时刻 (h)')
        ax.set_ylabel('功率 (kW)')
        ax2.set_ylabel('电价 (元/kWh)')
        ax.set_title('电网交互与电价')
        ax.grid(True, alpha=0.3, axis='y')
        ax.set_xlim(0.5, 24.5)
        
        lines1, labels1 = ax.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax.legend(lines1 + lines2, labels1 + labels2, loc='upper left', bbox_to_anchor=(1.05, 1))
        
        # 5. 新能源利用
        ax = axes[2, 0]
        
        wind_total = sum(self.forecasts["wind_power"])
        pv_total = sum(self.forecasts["pv_power"])
        wind_used_total = sum([self.forecasts["wind_power"][t] - self.results["wind_curtailment"][t] for t in range(T)])
        pv_used_total = sum([self.forecasts["pv_power"][t] - self.results["pv_curtailment"][t] for t in range(T)])
        wind_curtail_total = sum(self.results["wind_curtailment"])
        pv_curtail_total = sum(self.results["pv_curtailment"])
        
        categories = ['风电', '光伏']
        used = [wind_used_total, pv_used_total]
        curtailed = [wind_curtail_total, pv_curtail_total]
        
        x = np.arange(len(categories))
        width = 0.35
        
        ax.bar(x - width/2, used, width, label='利用量', color=['#4CAF50', '#FFC107'])
        ax.bar(x + width/2, curtailed, width, label='弃电量', color=['#81C784', '#FFD54F'])
        
        ax.set_xlabel('新能源类型')
        ax.set_ylabel('电量 (kWh)')
        ax.set_title('新能源利用情况')
        ax.set_xticks(x)
        ax.set_xticklabels(categories)
        ax.legend()
        ax.grid(True, alpha=0.3, axis='y')
        
        # 在柱子上添加数值
        for i, (u, c) in enumerate(zip(used, curtailed)):
            ax.text(i - width/2, u + max(used + curtailed)*0.01, f'{u:.0f}', 
                   ha='center', va='bottom', fontsize=9)
            ax.text(i + width/2, c + max(used + curtailed)*0.01, f'{c:.0f}', 
                   ha='center', va='bottom', fontsize=9)
        
        # 6. 成本与排放
        ax = axes[2, 1]
        ax.axis('off')
        
        summary = self.results["summary"]
        text_content = (
            f"📊 调度结果汇总\n\n"
            f"💰 经济性指标:\n"
            f"   总能源成本: {summary['total_energy_cost']:.2f} 元\n"
            f"   碳成本: {summary['total_carbon_cost']:.2f} 元\n"
            f"   总成本: {summary['total_cost']:.2f} 元\n"
            f"   平均度电成本: {summary['total_cost']/sum(self.forecasts['electrical_load']):.3f} 元/kWh\n\n"
            f"🌱 环保指标:\n"
            f"   总碳排放: {summary['total_carbon_emission']:.2f} kgCO₂\n"
            f"   可再生能源渗透率: {summary['renewable_penetration']*100:.1f}%\n"
            f"   总弃电率: {summary['curtailment_rate']*100:.1f}%\n\n"
            f"⚡ 电力指标:\n"
            f"   风电发电量: {summary['total_wind_gen']:.1f} kWh\n"
            f"   光伏发电量: {summary['total_pv_gen']:.1f} kWh\n"
            f"   CHP发电量: {summary['total_chp_gen']:.1f} kWh\n"
            f"   电网购电量: {summary['total_grid_purchase']:.1f} kWh\n"
            f"   电网售电量: {summary['total_grid_sell']:.1f} kWh"
        )
        
        ax.text(0.1, 0.5, text_content, transform=ax.transAxes, fontsize=9,
                verticalalignment='center', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            logger.info(f"调度结果图已保存至: {save_path}")
        
        plt.show()
    
    def save_results(self, filename: str = "dispatch_results.xlsx"):
        """保存调度结果到Excel文件"""
        if self.schedule is None:
            raise ValueError("没有可保存的调度结果")
        
        # 创建Excel写入器
        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            # 保存调度计划表
            self.schedule.to_excel(writer, sheet_name='调度计划', index=False)
            
            # 保存汇总信息
            summary_df = pd.DataFrame([self.results["summary"]])
            summary_df.to_excel(writer, sheet_name='汇总信息', index=False)
            
            # 保存配置参数
            config_df = pd.DataFrame([self.config])
            config_df.to_excel(writer, sheet_name='配置参数', index=False)
            
            # 保存容量配置
            capacities_df = pd.DataFrame([self.capacities])
            capacities_df.to_excel(writer, sheet_name='容量配置', index=False)
        
        logger.info(f"调度结果已保存至: {filename}")


# 示例使用代码
def main():
    """主函数：演示调度脚本的使用"""
    
    # 1. 定义系统容量（示例数据，来自之前的容量优化结果）
    capacities = {
        "wind_capacity": 450.0,  # kW
        "pv_capacity": 380.0,    # kW
        "battery_capacity": 1200.0,  # kWh
        "battery_power": 240.0,  # kW
        "chp_capacity": 300.0,   # kW
        "gas_boiler_capacity": 200.0,  # kW
        "electric_boiler_capacity": 150.0,  # kW
        "heat_pump_capacity": 100.0,  # kW
        "heat_storage_capacity": 800.0,  # kWh
        "grid_connection": 500.0,  # kW
    }
    
    # 2. 创建调度器
    scheduler = EnergySystemScheduler(capacities)
    
    # 3. 生成或加载预测数据
    np.random.seed(42)  # 设置随机种子以便复现
    
    # 生成24小时预测数据
    forecasts = {
        "electrical_load": [200 + 100 * np.sin(2 * np.pi * (h-6)/24) + 20 * np.random.randn() 
                           for h in range(24)],  # 电负荷
        "heat_load": [150 + 80 * np.sin(2 * np.pi * (h-6)/24) + 15 * np.random.randn() 
                     for h in range(24)],  # 热负荷
        "wind_power": [capacities["wind_capacity"] * (0.4 + 0.3 * np.sin(2 * np.pi * (h+6)/24) + 0.1 * np.random.randn())
                      for h in range(24)],  # 风电预测
        "pv_power": [capacities["pv_capacity"] * max(0, np.sin(np.pi * (h-6)/12)) + 5 * np.random.randn()
                    for h in range(24)],  # 光伏预测
    }
    
    # 设置分时电价
    # 峰时段: 8-12, 18-22 (电价高)
    # 平时段: 12-18, 22-24
    # 谷时段: 0-8
    price_buy = []
    price_sell = []
    for h in range(24):
        if 8 <= h < 12 or 18 <= h < 22:  # 峰时段
            price_buy.append(0.8)
            price_sell.append(0.4)
        elif 12 <= h < 18 or 22 <= h < 24:  # 平时段
            price_buy.append(0.5)
            price_sell.append(0.25)
        else:  # 谷时段
            price_buy.append(0.3)
            price_sell.append(0.15)
    
    forecasts["electricity_price_buy"] = price_buy
    forecasts["electricity_price_sell"] = price_sell
    
    # 4. 加载预测数据
    scheduler.load_forecast_data(forecasts)
    
    # 5. 执行优化调度
    print("=" * 60)
    print("综合能源系统日前经济调度优化")
    print("=" * 60)
    
    try:
        # 尝试使用MILP优化
        results = scheduler.optimize_schedule(method="milp", solver="highs", time_limit=30)
        print("✓ 使用MILP优化完成")
    except Exception as e:
        print(f"⚠ MILP优化失败: {e}")
        print("尝试使用启发式方法...")
        results = scheduler.optimize_schedule(method="heuristic")
        print("✓ 使用启发式优化完成")
    
    # 6. 显示汇总结果
    summary = results["summary"]
    print("\n" + "=" * 60)
    print("调度结果汇总")
    print("=" * 60)
    print(f"总能源成本: {summary['total_energy_cost']:.2f} 元")
    print(f"总碳排放: {summary['total_carbon_emission']:.2f} kgCO₂")
    print(f"碳成本: {summary['total_carbon_cost']:.2f} 元")
    print(f"总成本: {summary['total_cost']:.2f} 元")
    print(f"可再生能源渗透率: {summary['renewable_penetration']*100:.2f}%")
    print(f"弃电率: {summary['curtailment_rate']*100:.2f}%")
    
    # 7. 可视化结果
    scheduler.visualize_schedule(save_path="dispatch_schedule.png")
    
    # 8. 保存结果到Excel
    scheduler.save_results("dispatch_results.xlsx")
    
    # 9. 显示前几小时的调度计划
    print("\n前5小时调度计划:")
    print(scheduler.schedule.head())
    
    return scheduler


if __name__ == "__main__":
    # 检查必要库
    try:
        import pulp
        print("✓ PuLP库已安装")
    except ImportError:
        print("⚠ 未安装PuLP库，将使用启发式方法")
        print("  如需使用MILP优化，请运行: pip install pulp")
    
    try:
        import pandas as pd
        print("✓ pandas库已安装")
    except ImportError:
        print("✗ 未安装pandas库，部分功能将受限")
        print("  请运行: pip install pandas")
    
    # 运行主程序
    scheduler = main()