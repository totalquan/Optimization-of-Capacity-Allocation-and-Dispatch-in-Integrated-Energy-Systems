import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
import random
from typing import List, Tuple, Dict
import json

class HybridEnergySystem:
    """风光氢储混合能源系统容量配置优化类"""
    
    def __init__(self, config: Dict = None):
        """
        初始化混合能源系统
        
        参数:
        config: 系统配置参数
        """
        if config is None:
            config = self.default_config()
        self.config = config
        
        # 加载风光资源数据
        self.load_resource_data()
        
        # 初始化优化变量范围
        self.init_decision_variables()
        
    def default_config(self) -> Dict:
        """返回默认系统配置"""
        return {
            # 经济参数
            "discount_rate": 0.08,  # 折现率
            "project_lifetime": 20,  # 项目寿命(年)
            
            # 设备成本参数(元/kW或元/kWh)
            "cost_wind": 6500,  # 风电单位投资成本(元/kW)
            "cost_pv": 3500,   # 光伏单位投资成本(元/kW)
            "cost_battery": 1200,  # 蓄电池单位投资成本(元/kWh)
            "cost_power_battery": 800,  # 蓄电池功率单位成本(元/kW)
            "cost_electrolyzer": 3000,  # 电解槽单位投资成本(元/kW)
            "cost_fuel_cell": 5000,  # 燃料电池单位投资成本(元/kW)
            "cost_h2_tank": 800,  # 储氢罐单位投资成本(元/kg)
            
            # 运维成本系数(占投资成本的比例)
            "om_wind": 0.02,
            "om_pv": 0.015,
            "om_battery": 0.01,
            "om_electrolyzer": 0.03,
            "om_fuel_cell": 0.04,
            "om_h2_tank": 0.005,
            
            # 技术参数
            "wind_efficiency": 0.35,  # 风机效率
            "pv_efficiency": 0.18,  # 光伏效率
            "electrolyzer_efficiency": 0.7,  # 电解槽效率
            "fuel_cell_efficiency": 0.5,  # 燃料电池效率
            "battery_charge_eff": 0.95,  # 蓄电池充电效率
            "battery_discharge_eff": 0.95,  # 蓄电池放电效率
            "battery_dod": 0.9,  # 蓄电池放电深度
            "h2_lhv": 33.33,  # 氢气低热值(kWh/kg)
            
            # 约束参数
            "reliability_target": 0.95,  # 供电可靠性目标(缺电率<=5%)
            "renewable_penetration_min": 0.5,  # 最小可再生能源渗透率
        }
    
    def load_resource_data(self):
        """加载风光资源数据(这里使用模拟数据)"""
        # 生成一年的小时级数据(8760小时)
        self.hours_per_year = 8760
        
        # 风速数据(m/s) - 模拟年变化
        self.wind_speed = 5 + 3 * np.sin(2 * np.pi * np.arange(self.hours_per_year) / 8760) + \
                         1.5 * np.sin(2 * np.pi * np.arange(self.hours_per_year) / 8760 * 365 + np.pi/4) + \
                         0.5 * np.random.randn(self.hours_per_year)
        
        # 太阳辐照度数据(W/m²) - 模拟日变化和年变化
        hours = np.arange(self.hours_per_year)
        # 日变化
        daily_pattern = np.maximum(0, np.sin(np.pi * (hours % 24) / 12))
        # 年变化
        annual_pattern = 0.7 + 0.3 * np.sin(2 * np.pi * hours / 8760 - np.pi/2)
        
        self.solar_irradiance = 800 * daily_pattern * annual_pattern + \
                               50 * np.random.randn(self.hours_per_year)
        
        # 负荷数据(kW) - 模拟日负荷曲线
        base_load = 200  # 基础负荷
        daily_variation = 100 * np.sin(2 * np.pi * (hours % 24) / 24 - np.pi/2)
        seasonal_variation = 50 * np.sin(2 * np.pi * hours / 8760)
        
        self.load_profile = base_load + daily_variation + seasonal_variation + \
                           20 * np.random.randn(self.hours_per_year)
        
    def init_decision_variables(self):
        """初始化决策变量范围"""
        self.decision_vars = {
            "wind_capacity": {"min": 100, "max": 1000, "unit": "kW"},  # 风电容量
            "pv_capacity": {"min": 100, "max": 1000, "unit": "kW"},  # 光伏容量
            "battery_capacity": {"min": 200, "max": 2000, "unit": "kWh"},  # 蓄电池容量
            "battery_power": {"min": 50, "max": 500, "unit": "kW"},  # 蓄电池功率
            "electrolyzer_capacity": {"min": 50, "max": 500, "unit": "kW"},  # 电解槽容量
            "fuel_cell_capacity": {"min": 50, "max": 500, "unit": "kW"},  # 燃料电池容量
            "h2_tank_capacity": {"min": 50, "max": 1000, "unit": "kg"}  # 储氢罐容量
        }
        
    def wind_power_output(self, wind_speed: float, capacity: float) -> float:
        """
        计算风电功率输出
        
        参数:
        wind_speed: 风速(m/s)
        capacity: 风机额定容量(kW)
        
        返回:
        风电功率输出(kW)
        """
        # 标准功率曲线
        cut_in = 3.0  # 切入风速
        rated = 12.0  # 额定风速
        cut_out = 25.0  # 切出风速
        
        if wind_speed < cut_in or wind_speed > cut_out:
            return 0.0
        elif wind_speed < rated:
            # 立方关系
            return capacity * ((wind_speed - cut_in) / (rated - cut_in)) ** 3
        else:
            return capacity
    
    def pv_power_output(self, irradiance: float, capacity: float) -> float:
        """
        计算光伏功率输出
        
        参数:
        irradiance: 太阳辐照度(W/m²)
        capacity: 光伏额定容量(kW)
        
        返回:
        光伏功率输出(kW)
        """
        # 标准测试条件: 1000 W/m², 25°C
        stc_irradiance = 1000
        temperature_coef = -0.004
        cell_temp = 25 + (irradiance - 800) * 0.03
        
        # 考虑温度和辐照度影响
        power = capacity * (irradiance / stc_irradiance) * \
                (1 + temperature_coef * (cell_temp - 25))
        
        return max(0, power)
    
    def simulate_operation(self, capacities: List[float]) -> Dict:
        """
        模拟系统一年运行
        
        参数:
        capacities: 各设备容量列表 [风电, 光伏, 蓄电池容量, 蓄电池功率, 
                                  电解槽, 燃料电池, 储氢罐]
        
        返回:
        运行结果字典
        """
        # 解包容量
        wind_cap, pv_cap, batt_cap, batt_pwr, elec_cap, fc_cap, h2_cap = capacities
        
        # 初始化状态变量
        battery_soc = 0.5 * batt_cap  # 蓄电池初始SOC为50%
        h2_tank_soc = 0.5 * h2_cap  # 储氢罐初始SOC为50%
        
        # 统计变量
        total_load = 0
        total_wind_gen = 0
        total_pv_gen = 0
        total_shortage = 0
        total_curtailment = 0
        total_h2_production = 0
        total_h2_consumption = 0
        total_battery_charge = 0
        total_battery_discharge = 0
        
        # 逐小时模拟
        for hour in range(self.hours_per_year):
            # 获取当前小时数据
            wind_speed = self.wind_speed[hour]
            solar_irrad = self.solar_irradiance[hour]
            load = self.load_profile[hour]
            
            # 计算新能源发电
            wind_gen = self.wind_power_output(wind_speed, wind_cap)
            pv_gen = self.pv_power_output(solar_irrad, pv_cap)
            total_renewable = wind_gen + pv_gen
            
            # 计算功率平衡
            power_balance = total_renewable - load
            
            # 功率过剩情况
            if power_balance > 0:
                # 优先给蓄电池充电
                charge_power = min(power_balance, batt_pwr, 
                                 (batt_cap - battery_soc) / self.config["battery_charge_eff"])
                if charge_power > 0:
                    battery_soc += charge_power * self.config["battery_charge_eff"]
                    power_balance -= charge_power
                    total_battery_charge += charge_power
                
                # 如果还有过剩功率，给电解槽制氢
                if power_balance > 0 and elec_cap > 0:
                    electrolyzer_power = min(power_balance, elec_cap)
                    h2_production = electrolyzer_power * self.config["electrolyzer_efficiency"] / \
                                   self.config["h2_lhv"]
                    # 检查储氢罐容量
                    if h2_tank_soc + h2_production <= h2_cap:
                        h2_tank_soc += h2_production
                        power_balance -= electrolyzer_power
                        total_h2_production += h2_production
                    else:
                        # 储氢罐已满，只能弃电
                        total_curtailment += power_balance
                        power_balance = 0
                else:
                    # 没有电解槽或功率已用完，弃电
                    total_curtailment += power_balance
                    power_balance = 0
            
            # 功率不足情况
            elif power_balance < 0:
                power_deficit = -power_balance
                
                # 优先用蓄电池放电
                discharge_power = min(power_deficit, batt_pwr, 
                                    battery_soc * self.config["battery_discharge_eff"])
                if discharge_power > 0:
                    battery_soc -= discharge_power / self.config["battery_discharge_eff"]
                    power_deficit -= discharge_power
                    total_battery_discharge += discharge_power
                
                # 如果还有功率缺额，用燃料电池发电
                if power_deficit > 0 and fc_cap > 0 and h2_tank_soc > 0:
                    fuel_cell_power = min(power_deficit, fc_cap)
                    h2_consumption = fuel_cell_power / (self.config["fuel_cell_efficiency"] * 
                                                      self.config["h2_lhv"])
                    h2_consumption = min(h2_consumption, h2_tank_soc)
                    actual_power = h2_consumption * self.config["fuel_cell_efficiency"] * \
                                 self.config["h2_lhv"]
                    
                    h2_tank_soc -= h2_consumption
                    power_deficit -= actual_power
                    total_h2_consumption += h2_consumption
                
                # 记录缺电量
                if power_deficit > 0:
                    total_shortage += power_deficit
            
            # 更新统计
            total_load += load
            total_wind_gen += wind_gen
            total_pv_gen += pv_gen
        
        # 计算关键指标
        lpsp = total_shortage / total_load if total_load > 0 else 0  # 缺电率
        renewable_penetration = (total_wind_gen + total_pv_gen) / total_load if total_load > 0 else 0
        
        return {
            "lpsp": lpsp,
            "renewable_penetration": renewable_penetration,
            "total_wind_gen": total_wind_gen,
            "total_pv_gen": total_pv_gen,
            "total_shortage": total_shortage,
            "total_curtailment": total_curtailment,
            "total_h2_production": total_h2_production,
            "total_h2_consumption": total_h2_consumption,
            "total_battery_charge": total_battery_charge,
            "total_battery_discharge": total_battery_discharge,
        }
    
    def calculate_cost(self, capacities: List[float], op_results: Dict) -> Dict:
        """
        计算系统总成本
        
        参数:
        capacities: 各设备容量
        op_results: 运行结果
        
        返回:
        成本字典
        """
        # 解包容量
        wind_cap, pv_cap, batt_cap, batt_pwr, elec_cap, fc_cap, h2_cap = capacities
        
        # 1. 投资成本
        investment_cost = (
            wind_cap * self.config["cost_wind"] +
            pv_cap * self.config["cost_pv"] +
            batt_cap * self.config["cost_battery"] +
            batt_pwr * self.config["cost_power_battery"] +
            elec_cap * self.config["cost_electrolyzer"] +
            fc_cap * self.config["cost_fuel_cell"] +
            h2_cap * self.config["cost_h2_tank"]
        )
        
        # 2. 年运维成本
        annual_om_cost = (
            wind_cap * self.config["cost_wind"] * self.config["om_wind"] +
            pv_cap * self.config["cost_pv"] * self.config["om_pv"] +
            batt_cap * self.config["cost_battery"] * self.config["om_battery"] +
            elec_cap * self.config["cost_electrolyzer"] * self.config["om_electrolyzer"] +
            fc_cap * self.config["cost_fuel_cell"] * self.config["om_fuel_cell"] +
            h2_cap * self.config["cost_h2_tank"] * self.config["om_h2_tank"]
        )
        
        # 3. 年等值化成本(不考虑设备更换)
        crf = self.config["discount_rate"] * (1 + self.config["discount_rate"]) ** self.config["project_lifetime"]
        crf /= ((1 + self.config["discount_rate"]) ** self.config["project_lifetime"] - 1)
        
        annual_investment_cost = investment_cost * crf
        
        # 4. 总年成本
        total_annual_cost = annual_investment_cost + annual_om_cost
        
        # 5. 平准化度电成本(LCOE)
        total_generation = op_results["total_wind_gen"] + op_results["total_pv_gen"] + \
                          op_results["total_battery_discharge"] + \
                          (op_results["total_h2_consumption"] * self.config["h2_lhv"] * 
                           self.config["fuel_cell_efficiency"])
        
        lcoe = total_annual_cost / total_generation if total_generation > 0 else float('inf')
        
        return {
            "investment_cost": investment_cost,
            "annual_om_cost": annual_om_cost,
            "annual_investment_cost": annual_investment_cost,
            "total_annual_cost": total_annual_cost,
            "lcoe": lcoe,
        }


class ImprovedPSO:
    """改进的粒子群优化算法"""
    
    def __init__(self, n_particles=30, n_iterations=100, w=0.7, c1=1.5, c2=1.5):
        """
        初始化PSO算法
        
        参数:
        n_particles: 粒子数量
        n_iterations: 迭代次数
        w: 惯性权重
        c1: 个体学习因子
        c2: 社会学习因子
        """
        self.n_particles = n_particles
        self.n_iterations = n_iterations
        self.w = w
        self.c1 = c1
        self.c2 = c2
        
    def optimize(self, system: HybridEnergySystem, bounds: List[Tuple[float, float]]) -> Dict:
        """
        执行优化
        
        参数:
        system: 混合能源系统实例
        bounds: 决策变量边界列表
        
        返回:
        优化结果
        """
        n_vars = len(bounds)
        
        # 初始化粒子位置和速度
        positions = np.zeros((self.n_particles, n_vars))
        velocities = np.zeros((self.n_particles, n_vars))
        
        for i in range(n_vars):
            min_val, max_val = bounds[i]
            positions[:, i] = np.random.uniform(min_val, max_val, self.n_particles)
            velocities[:, i] = np.random.uniform(-(max_val-min_val)/10, (max_val-min_val)/10, 
                                                 self.n_particles)
        
        # 初始化个体最优
        personal_best_positions = positions.copy()
        personal_best_values = np.full(self.n_particles, float('inf'))
        
        # 初始化全局最优
        global_best_position = None
        global_best_value = float('inf')
        
        # 存储收敛历史
        convergence_history = []
        
        # 迭代优化
        for iteration in range(self.n_iterations):
            for i in range(self.n_particles):
                # 计算适应度值(目标函数)
                fitness = self.fitness_function(positions[i], system)
                
                # 更新个体最优
                if fitness < personal_best_values[i]:
                    personal_best_values[i] = fitness
                    personal_best_positions[i] = positions[i].copy()
                
                # 更新全局最优
                if fitness < global_best_value:
                    global_best_value = fitness
                    global_best_position = positions[i].copy()
            
            # 动态调整惯性权重
            w = self.w * (1 - iteration / self.n_iterations)
            
            # 更新粒子速度和位置
            for i in range(self.n_particles):
                r1 = np.random.rand(n_vars)
                r2 = np.random.rand(n_vars)
                
                velocities[i] = (w * velocities[i] +
                               self.c1 * r1 * (personal_best_positions[i] - positions[i]) +
                               self.c2 * r2 * (global_best_position - positions[i]))
                
                # 边界处理
                for j in range(n_vars):
                    positions[i, j] += velocities[i, j]
                    min_val, max_val = bounds[j]
                    positions[i, j] = np.clip(positions[i, j], min_val, max_val)
            
            convergence_history.append(global_best_value)
            
            if iteration % 20 == 0:
                print(f"迭代 {iteration}: 最佳适应度 = {global_best_value:.4f}")
        
        return {
            "best_position": global_best_position,
            "best_value": global_best_value,
            "convergence_history": convergence_history,
            "personal_best_positions": personal_best_positions,
            "personal_best_values": personal_best_values,
        }
    
    def fitness_function(self, x: np.ndarray, system: HybridEnergySystem) -> float:
        """
        适应度函数(目标函数)
        
        参数:
        x: 决策变量向量
        system: 混合能源系统实例
        
        返回:
        适应度值(越小越好)
        """
        # 运行模拟
        op_results = system.simulate_operation(x.tolist())
        
        # 计算成本
        cost_results = system.calculate_cost(x.tolist(), op_results)
        
        # 惩罚项系数
        penalty_coefficient = 1e6
        
        # 约束条件惩罚
        penalty = 0
        
        # 1. 缺电率约束
        lpsp = op_results["lpsp"]
        target_lpsp = system.config["reliability_target"]
        if lpsp > (1 - target_lpsp):
            penalty += penalty_coefficient * (lpsp - (1 - target_lpsp)) ** 2
        
        # 2. 可再生能源渗透率约束
        renewable_pen = op_results["renewable_penetration"]
        min_pen = system.config["renewable_penetration_min"]
        if renewable_pen < min_pen:
            penalty += penalty_coefficient * (min_pen - renewable_pen) ** 2
        
        # 3. 蓄电池功率约束(功率不能超过容量的某个倍数)
        battery_ratio = x[3] / x[2] if x[2] > 0 else 0  # 功率/容量比
        if battery_ratio > 2:  # 假设最大功率容量比为2
            penalty += penalty_coefficient * (battery_ratio - 2) ** 2
        
        # 目标函数: 平准化度电成本 + 惩罚项
        fitness = cost_results["lcoe"] + penalty
        
        return fitness


def main():
    """主函数: 运行优化并分析结果"""
    print("=" * 60)
    print("风光氢储混合能源系统容量配置优化")
    print("=" * 60)
    
    # 1. 创建混合能源系统实例
    system = HybridEnergySystem()
    
    # 2. 设置决策变量边界
    bounds = []
    for var_name, var_info in system.decision_vars.items():
        bounds.append((var_info["min"], var_info["max"]))
    
    print(f"决策变量数量: {len(bounds)}")
    print(f"决策变量范围: {bounds}")
    print()
    
    # 3. 创建优化器并执行优化
    print("开始优化...")
    pso = ImprovedPSO(n_particles=30, n_iterations=100)
    results = pso.optimize(system, bounds)
    
    print("\n" + "=" * 60)
    print("优化结果")
    print("=" * 60)
    
    # 4. 显示优化结果
    best_capacities = results["best_position"]
    var_names = list(system.decision_vars.keys())
    
    print("最优容量配置:")
    for i, (var_name, capacity) in enumerate(zip(var_names, best_capacities)):
        unit = system.decision_vars[var_name]["unit"]
        print(f"  {var_name:20s}: {capacity:8.2f} {unit}")
    
    print()
    
    # 5. 分析最优配置的性能
    print("系统性能分析:")
    op_results = system.simulate_operation(best_capacities.tolist())
    cost_results = system.calculate_cost(best_capacities.tolist(), op_results)
    
    print(f"  缺电率(LPSP): {op_results['lpsp']*100:.2f}%")
    print(f"  可再生能源渗透率: {op_results['renewable_penetration']*100:.2f}%")
    print(f"  年风电发电量: {op_results['total_wind_gen']/1000:.2f} MWh")
    print(f"  年光伏发电量: {op_results['total_pv_gen']/1000:.2f} MWh")
    print(f"  年弃电量: {op_results['total_curtailment']/1000:.2f} MWh")
    print(f"  年制氢量: {op_results['total_h2_production']:.2f} kg")
    print(f"  年氢耗量: {op_results['total_h2_consumption']:.2f} kg")
    print()
    
    print("经济性分析:")
    print(f"  初始投资成本: {cost_results['investment_cost']/10000:.2f} 万元")
    print(f"  年运维成本: {cost_results['annual_om_cost']/10000:.2f} 万元/年")
    print(f"  年投资等值成本: {cost_results['annual_investment_cost']/10000:.2f} 万元/年")
    print(f"  总年成本: {cost_results['total_annual_cost']/10000:.2f} 万元/年")
    print(f"  平准化度电成本(LCOE): {cost_results['lcoe']:.3f} 元/kWh")
    
    # 6. 可视化结果
    visualize_results(results, system, best_capacities, op_results, cost_results)
    
    return {
        "system": system,
        "optimizer": pso,
        "results": results,
        "best_capacities": best_capacities,
        "op_results": op_results,
        "cost_results": cost_results,
    }


def visualize_results(results, system, best_capacities, op_results, cost_results):
    """可视化优化结果"""
    fig, axes = plt.subplots(2, 3, figsize=(15, 10))
    
    # 1. 收敛曲线
    ax = axes[0, 0]
    ax.plot(results["convergence_history"], 'b-', linewidth=2)
    ax.set_xlabel('迭代次数')
    ax.set_ylabel('适应度值(LCOE + 惩罚)')
    ax.set_title('PSO算法收敛曲线')
    ax.grid(True, alpha=0.3)
    
    # 2. 最优容量配置柱状图
    ax = axes[0, 1]
    var_names = list(system.decision_vars.keys())
    units = [system.decision_vars[v]["unit"] for v in var_names]
    
    x_pos = np.arange(len(var_names))
    bars = ax.bar(x_pos, best_capacities)
    ax.set_xlabel('设备类型')
    ax.set_ylabel('容量')
    ax.set_title('最优容量配置')
    ax.set_xticks(x_pos)
    ax.set_xticklabels([f"{n}\n({u})" for n, u in zip(var_names, units)], rotation=45, ha='right')
    
    # 在柱子上添加数值标签
    for bar, val in zip(bars, best_capacities):
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height + max(best_capacities)*0.02,
                f'{val:.1f}', ha='center', va='bottom', fontsize=9)
    
    # 3. 能源组成饼图
    ax = axes[0, 2]
    total_gen = op_results['total_wind_gen'] + op_results['total_pv_gen'] + \
                op_results['total_battery_discharge'] + \
                (op_results['total_h2_consumption'] * system.config['h2_lhv'] * 
                 system.config['fuel_cell_efficiency'])
    
    if total_gen > 0:
        labels = ['风电', '光伏', '蓄电池放电', '燃料电池']
        sizes = [
            op_results['total_wind_gen'] / total_gen * 100,
            op_results['total_pv_gen'] / total_gen * 100,
            op_results['total_battery_discharge'] / total_gen * 100,
            (op_results['total_h2_consumption'] * system.config['h2_lhv'] * 
             system.config['fuel_cell_efficiency']) / total_gen * 100
        ]
        colors = ['#4CAF50', '#FFC107', '#2196F3', '#F44336']
        
        wedges, texts, autotexts = ax.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%',
                                         startangle=90)
        ax.set_title('年发电量组成')
        ax.axis('equal')
    
    # 4. 成本组成柱状图
    ax = axes[1, 0]
    cost_labels = ['风电', '光伏', '蓄电池', '蓄电池功率', '电解槽', '燃料电池', '储氢罐']
    cost_values = [
        best_capacities[0] * system.config['cost_wind'],
        best_capacities[1] * system.config['cost_pv'],
        best_capacities[2] * system.config['cost_battery'],
        best_capacities[3] * system.config['cost_power_battery'],
        best_capacities[4] * system.config['cost_electrolyzer'],
        best_capacities[5] * system.config['cost_fuel_cell'],
        best_capacities[6] * system.config['cost_h2_tank']
    ]
    
    x_pos = np.arange(len(cost_labels))
    bars = ax.bar(x_pos, np.array(cost_values)/10000)  # 转换为万元
    ax.set_xlabel('设备类型')
    ax.set_ylabel('投资成本(万元)')
    ax.set_title('各设备投资成本')
    ax.set_xticks(x_pos)
    ax.set_xticklabels(cost_labels, rotation=45, ha='right')
    ax.grid(True, alpha=0.3, axis='y')
    
    # 5. 典型日运行曲线
    ax = axes[1, 1]
    # 选取夏季某一天(7月1日)的数据
    start_hour = 24 * 180  # 假设7月1日是第181天
    end_hour = start_hour + 24
    
    hours = np.arange(24)
    wind_gen = [system.wind_power_output(system.wind_speed[h+start_hour], best_capacities[0]) 
                for h in hours]
    pv_gen = [system.pv_power_output(system.solar_irradiance[h+start_hour], best_capacities[1]) 
              for h in hours]
    load = [system.load_profile[h+start_hour] for h in hours]
    
    ax.plot(hours, wind_gen, 'g-', label='风电', linewidth=2)
    ax.plot(hours, pv_gen, 'y-', label='光伏', linewidth=2)
    ax.plot(hours, load, 'r-', label='负荷', linewidth=2)
    ax.fill_between(hours, 0, wind_gen, alpha=0.3, color='green')
    ax.fill_between(hours, wind_gen, np.array(wind_gen)+np.array(pv_gen), alpha=0.3, color='yellow')
    
    ax.set_xlabel('小时')
    ax.set_ylabel('功率(kW)')
    ax.set_title('典型日功率曲线')
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0, 23)
    
    # 6. 关键性能指标
    ax = axes[1, 2]
    ax.axis('off')
    
    metrics_text = (
        f"系统关键性能指标:\n\n"
        f"缺电率(LPSP): {op_results['lpsp']*100:.2f}%\n"
        f"可再生能源渗透率: {op_results['renewable_penetration']*100:.2f}%\n"
        f"年总发电量: {total_gen/1000:.1f} MWh\n"
        f"年负荷总量: {sum(system.load_profile)/1000:.1f} MWh\n"
        f"年弃电率: {op_results['total_curtailment']/max(total_gen, 1)*100:.2f}%\n"
        f"制氢效率: {op_results['total_h2_production']*system.config['h2_lhv']/max(op_results['total_wind_gen']+op_results['total_pv_gen'], 1)*100:.1f}%\n"
        f"平准化度电成本: {cost_results['lcoe']:.3f} 元/kWh\n"
        f"总投资成本: {cost_results['investment_cost']/10000:.1f} 万元"
    )
    
    ax.text(0.1, 0.5, metrics_text, transform=ax.transAxes, fontsize=10,
            verticalalignment='center', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
    
    plt.tight_layout()
    plt.savefig('hybrid_energy_optimization_results.png', dpi=300, bbox_inches='tight')
    plt.show()
    
    print("\n结果图表已保存为 'hybrid_energy_optimization_results.png'")


if __name__ == "__main__":
    # 运行主程序
    result_data = main()
    
    # 保存结果到文件
    output_data = {
        "best_capacities": result_data["best_capacities"].tolist(),
        "operation_results": result_data["op_results"],
        "cost_results": result_data["cost_results"],
        "config": result_data["system"].config
    }
    
    with open("optimization_results.json", "w") as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print("\n详细结果已保存到 'optimization_results.json'")
