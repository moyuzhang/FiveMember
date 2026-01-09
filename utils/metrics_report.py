"""
指标聚合报告模块

提供:
1. 指标数据聚合
2. 报告生成
3. 性能趋势分析
4. 导出功能

使用场景:
- 生成性能报告
- 分析系统趋势
- 导出监控数据
- 告警阈值检测
"""
import time
import json
import threading
import statistics
from typing import Dict, List, Optional, Any, Callable, Tuple
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from collections import defaultdict
from utils.logger import get_logger

logger = get_logger('metrics_report')


class MetricType(Enum):
    """指标类型"""
    COUNTER = "counter"         # 计数器
    GAUGE = "gauge"             # 仪表盘
    HISTOGRAM = "histogram"     # 直方图
    TIMER = "timer"             # 计时器


class AggregationType(Enum):
    """聚合类型"""
    SUM = "sum"
    AVG = "avg"
    MIN = "min"
    MAX = "max"
    COUNT = "count"
    P50 = "p50"     # 50百分位
    P90 = "p90"     # 90百分位
    P95 = "p95"     # 95百分位
    P99 = "p99"     # 99百分位


@dataclass
class MetricPoint:
    """指标数据点"""
    name: str
    value: float
    timestamp: float = field(default_factory=time.time)
    tags: Dict[str, str] = field(default_factory=dict)
    metric_type: MetricType = MetricType.GAUGE

    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'value': self.value,
            'timestamp': self.timestamp,
            'tags': self.tags,
            'type': self.metric_type.value
        }


@dataclass
class AggregatedMetric:
    """聚合后的指标"""
    name: str
    count: int = 0
    sum_value: float = 0
    min_value: float = float('inf')
    max_value: float = float('-inf')
    values: List[float] = field(default_factory=list)
    start_time: float = field(default_factory=time.time)
    end_time: float = field(default_factory=time.time)
    tags: Dict[str, str] = field(default_factory=dict)

    @property
    def avg(self) -> float:
        return self.sum_value / self.count if self.count > 0 else 0

    @property
    def p50(self) -> float:
        return self._percentile(50)

    @property
    def p90(self) -> float:
        return self._percentile(90)

    @property
    def p95(self) -> float:
        return self._percentile(95)

    @property
    def p99(self) -> float:
        return self._percentile(99)

    def _percentile(self, p: int) -> float:
        if not self.values:
            return 0
        sorted_values = sorted(self.values)
        k = (len(sorted_values) - 1) * p / 100
        f = int(k)
        c = f + 1
        if c >= len(sorted_values):
            return sorted_values[-1]
        return sorted_values[f] + (k - f) * (sorted_values[c] - sorted_values[f])

    def add(self, value: float, timestamp: float = None):
        """添加数据点"""
        self.count += 1
        self.sum_value += value
        self.min_value = min(self.min_value, value)
        self.max_value = max(self.max_value, value)
        self.values.append(value)
        if timestamp:
            self.end_time = max(self.end_time, timestamp)

    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'count': self.count,
            'sum': self.sum_value,
            'avg': self.avg,
            'min': self.min_value if self.min_value != float('inf') else 0,
            'max': self.max_value if self.max_value != float('-inf') else 0,
            'p50': self.p50,
            'p90': self.p90,
            'p95': self.p95,
            'p99': self.p99,
            'start_time': self.start_time,
            'end_time': self.end_time,
            'tags': self.tags
        }


@dataclass
class MetricAlert:
    """指标告警"""
    name: str
    metric_name: str
    condition: str      # "gt", "lt", "eq", "gte", "lte"
    threshold: float
    aggregation: AggregationType = AggregationType.AVG
    callback: Callable[[str, float], None] = None
    cooldown: float = 60  # 冷却时间（秒）
    last_triggered: float = 0


@dataclass
class ReportSection:
    """报告章节"""
    title: str
    metrics: List[AggregatedMetric] = field(default_factory=list)
    summary: str = ""
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            'title': self.title,
            'summary': self.summary,
            'warnings': self.warnings,
            'metrics': [m.to_dict() for m in self.metrics]
        }


class MetricsCollector:
    """
    指标收集器

    收集和存储原始指标数据

    使用示例:
        collector = MetricsCollector()

        # 记录指标
        collector.record("http_requests", 1, tags={"method": "GET"})
        collector.record("response_time", 0.5, metric_type=MetricType.TIMER)

        # 获取数据
        points = collector.get_points("http_requests")
    """

    def __init__(self, max_points: int = 10000, retention_seconds: float = 3600):
        """
        Args:
            max_points: 每个指标最大数据点数
            retention_seconds: 数据保留时间（秒）
        """
        self._points: Dict[str, List[MetricPoint]] = defaultdict(list)
        self._lock = threading.RLock()
        self._max_points = max_points
        self._retention = retention_seconds

        logger.debug(f"指标收集器已创建，最大点数: {max_points}，保留时间: {retention_seconds}秒")

    def record(
            self,
            name: str,
            value: float,
            tags: Dict[str, str] = None,
            metric_type: MetricType = MetricType.GAUGE,
            timestamp: float = None
    ):
        """记录指标"""
        point = MetricPoint(
            name=name,
            value=value,
            timestamp=timestamp or time.time(),
            tags=tags or {},
            metric_type=metric_type
        )

        with self._lock:
            self._points[name].append(point)

            # 限制数据点数量
            if len(self._points[name]) > self._max_points:
                self._points[name] = self._points[name][-self._max_points:]

    def get_points(
            self,
            name: str,
            start_time: float = None,
            end_time: float = None,
            tags: Dict[str, str] = None
    ) -> List[MetricPoint]:
        """获取指标数据点"""
        with self._lock:
            points = self._points.get(name, [])

            # 时间过滤
            if start_time:
                points = [p for p in points if p.timestamp >= start_time]
            if end_time:
                points = [p for p in points if p.timestamp <= end_time]

            # 标签过滤
            if tags:
                points = [p for p in points
                          if all(p.tags.get(k) == v for k, v in tags.items())]

            return list(points)

    def get_metric_names(self) -> List[str]:
        """获取所有指标名称"""
        with self._lock:
            return list(self._points.keys())

    def cleanup(self, before_time: float = None):
        """清理过期数据"""
        if before_time is None:
            before_time = time.time() - self._retention

        with self._lock:
            for name in self._points:
                self._points[name] = [
                    p for p in self._points[name]
                    if p.timestamp >= before_time
                ]

    def clear(self, name: str = None):
        """清空数据"""
        with self._lock:
            if name:
                self._points[name] = []
            else:
                self._points.clear()

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._lock:
            return {
                'total_metrics': len(self._points),
                'total_points': sum(len(p) for p in self._points.values()),
                'metrics': {name: len(points) for name, points in self._points.items()}
            }


class MetricsAggregator:
    """
    指标聚合器

    对原始指标进行聚合计算

    使用示例:
        aggregator = MetricsAggregator(collector)

        # 聚合指标
        result = aggregator.aggregate(
            "response_time",
            start_time=time.time() - 3600,
            aggregations=[AggregationType.AVG, AggregationType.P95]
        )
    """

    def __init__(self, collector: MetricsCollector):
        self._collector = collector
        self._lock = threading.RLock()

    def aggregate(
            self,
            name: str,
            start_time: float = None,
            end_time: float = None,
            tags: Dict[str, str] = None,
            group_by: List[str] = None
    ) -> Dict[str, AggregatedMetric]:
        """
        聚合指标

        Args:
            name: 指标名称
            start_time: 开始时间
            end_time: 结束时间
            tags: 标签过滤
            group_by: 分组字段

        Returns:
            聚合结果 {group_key: AggregatedMetric}
        """
        points = self._collector.get_points(name, start_time, end_time, tags)

        if not points:
            return {}

        # 分组聚合
        groups: Dict[str, AggregatedMetric] = {}

        for point in points:
            # 生成分组键
            if group_by:
                key = "_".join(str(point.tags.get(g, "")) for g in group_by)
            else:
                key = "all"

            if key not in groups:
                groups[key] = AggregatedMetric(
                    name=name,
                    tags=dict(point.tags) if group_by else {},
                    start_time=point.timestamp
                )

            groups[key].add(point.value, point.timestamp)

        return groups

    def aggregate_all(
            self,
            start_time: float = None,
            end_time: float = None
    ) -> Dict[str, AggregatedMetric]:
        """聚合所有指标"""
        results = {}
        for name in self._collector.get_metric_names():
            agg = self.aggregate(name, start_time, end_time)
            if "all" in agg:
                results[name] = agg["all"]
        return results

    def calculate_rate(
            self,
            name: str,
            window_seconds: float = 60,
            start_time: float = None,
            end_time: float = None
    ) -> List[Tuple[float, float]]:
        """
        计算速率（每秒）

        Returns:
            [(timestamp, rate), ...]
        """
        if end_time is None:
            end_time = time.time()
        if start_time is None:
            start_time = end_time - 3600

        points = self._collector.get_points(name, start_time, end_time)
        if not points:
            return []

        rates = []
        window_start = start_time

        while window_start < end_time:
            window_end = window_start + window_seconds
            window_points = [p for p in points
                            if window_start <= p.timestamp < window_end]

            if window_points:
                total = sum(p.value for p in window_points)
                rate = total / window_seconds
                rates.append((window_start + window_seconds / 2, rate))

            window_start = window_end

        return rates


class MetricsReporter:
    """
    指标报告器

    生成格式化的性能报告

    使用示例:
        reporter = MetricsReporter(aggregator)

        # 生成报告
        report = reporter.generate_report(
            title="性能报告",
            period_hours=24
        )

        # 导出
        reporter.export_json("report.json")
        reporter.export_text("report.txt")
    """

    def __init__(self, aggregator: MetricsAggregator):
        self._aggregator = aggregator
        self._alerts: List[MetricAlert] = []
        self._lock = threading.RLock()

    def add_alert(self, alert: MetricAlert):
        """添加告警规则"""
        with self._lock:
            self._alerts.append(alert)

    def check_alerts(self, metrics: Dict[str, AggregatedMetric]) -> List[str]:
        """检查告警"""
        triggered = []

        with self._lock:
            now = time.time()

            for alert in self._alerts:
                if alert.metric_name not in metrics:
                    continue

                metric = metrics[alert.metric_name]

                # 获取聚合值
                if alert.aggregation == AggregationType.AVG:
                    value = metric.avg
                elif alert.aggregation == AggregationType.MAX:
                    value = metric.max_value
                elif alert.aggregation == AggregationType.MIN:
                    value = metric.min_value
                elif alert.aggregation == AggregationType.P95:
                    value = metric.p95
                elif alert.aggregation == AggregationType.P99:
                    value = metric.p99
                else:
                    value = metric.avg

                # 检查条件
                should_trigger = False
                if alert.condition == "gt" and value > alert.threshold:
                    should_trigger = True
                elif alert.condition == "lt" and value < alert.threshold:
                    should_trigger = True
                elif alert.condition == "gte" and value >= alert.threshold:
                    should_trigger = True
                elif alert.condition == "lte" and value <= alert.threshold:
                    should_trigger = True
                elif alert.condition == "eq" and value == alert.threshold:
                    should_trigger = True

                # 检查冷却
                if should_trigger and (now - alert.last_triggered) >= alert.cooldown:
                    alert.last_triggered = now
                    msg = f"{alert.name}: {alert.metric_name} {alert.condition} {alert.threshold} (当前值: {value:.2f})"
                    triggered.append(msg)

                    if alert.callback:
                        try:
                            alert.callback(alert.metric_name, value)
                        except Exception as e:
                            logger.error(f"告警回调执行失败: {e}")

        return triggered

    def generate_report(
            self,
            title: str = "性能报告",
            period_hours: float = 1,
            sections: List[str] = None
    ) -> Dict[str, Any]:
        """
        生成报告

        Args:
            title: 报告标题
            period_hours: 报告周期（小时）
            sections: 要包含的章节（指标前缀）

        Returns:
            报告数据
        """
        end_time = time.time()
        start_time = end_time - period_hours * 3600

        # 获取聚合数据
        all_metrics = self._aggregator.aggregate_all(start_time, end_time)

        # 检查告警
        alerts = self.check_alerts(all_metrics)

        # 按章节分组
        report_sections: Dict[str, ReportSection] = {}

        for name, metric in all_metrics.items():
            # 确定章节
            if sections:
                section_name = next((s for s in sections if name.startswith(s)), "其他")
            else:
                parts = name.split('_')
                section_name = parts[0] if parts else "其他"

            if section_name not in report_sections:
                report_sections[section_name] = ReportSection(
                    title=section_name.upper()
                )

            report_sections[section_name].metrics.append(metric)

        # 生成概要
        total_requests = sum(m.count for m in all_metrics.values())
        avg_response = statistics.mean([m.avg for m in all_metrics.values()]) if all_metrics else 0

        report = {
            'title': title,
            'generated_at': datetime.now().isoformat(),
            'period': {
                'start': datetime.fromtimestamp(start_time).isoformat(),
                'end': datetime.fromtimestamp(end_time).isoformat(),
                'hours': period_hours
            },
            'summary': {
                'total_metrics': len(all_metrics),
                'total_data_points': total_requests,
                'avg_value': round(avg_response, 4)
            },
            'alerts': alerts,
            'sections': {name: section.to_dict()
                        for name, section in report_sections.items()}
        }

        return report

    def export_json(self, filepath: str, **kwargs):
        """导出JSON格式报告"""
        report = self.generate_report(**kwargs)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        logger.info(f"报告已导出: {filepath}")

    def export_text(self, filepath: str, **kwargs):
        """导出文本格式报告"""
        report = self.generate_report(**kwargs)

        lines = []
        lines.append("=" * 60)
        lines.append(f"  {report['title']}")
        lines.append("=" * 60)
        lines.append(f"生成时间: {report['generated_at']}")
        lines.append(f"统计周期: {report['period']['start']} - {report['period']['end']}")
        lines.append("")

        # 概要
        lines.append("-" * 40)
        lines.append("概要")
        lines.append("-" * 40)
        lines.append(f"  指标数量: {report['summary']['total_metrics']}")
        lines.append(f"  数据点数: {report['summary']['total_data_points']}")
        lines.append(f"  平均值: {report['summary']['avg_value']:.4f}")
        lines.append("")

        # 告警
        if report['alerts']:
            lines.append("-" * 40)
            lines.append("告警")
            lines.append("-" * 40)
            for alert in report['alerts']:
                lines.append(f"  [!] {alert}")
            lines.append("")

        # 各章节
        for section_name, section in report['sections'].items():
            lines.append("-" * 40)
            lines.append(section['title'])
            lines.append("-" * 40)

            for metric in section['metrics']:
                lines.append(f"  {metric['name']}:")
                lines.append(f"    计数: {metric['count']}")
                lines.append(f"    平均: {metric['avg']:.4f}")
                lines.append(f"    最小: {metric['min']:.4f}")
                lines.append(f"    最大: {metric['max']:.4f}")
                lines.append(f"    P95:  {metric['p95']:.4f}")
                lines.append(f"    P99:  {metric['p99']:.4f}")
            lines.append("")

        lines.append("=" * 60)

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        logger.info(f"报告已导出: {filepath}")

    def export_csv(self, filepath: str, **kwargs):
        """导出CSV格式报告"""
        report = self.generate_report(**kwargs)

        lines = [
            "metric_name,count,sum,avg,min,max,p50,p90,p95,p99"
        ]

        for section in report['sections'].values():
            for metric in section['metrics']:
                lines.append(
                    f"{metric['name']},{metric['count']},{metric['sum']},"
                    f"{metric['avg']},{metric['min']},{metric['max']},"
                    f"{metric['p50']},{metric['p90']},{metric['p95']},{metric['p99']}"
                )

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        logger.info(f"报告已导出: {filepath}")


class TrendAnalyzer:
    """
    趋势分析器

    分析指标趋势变化

    使用示例:
        analyzer = TrendAnalyzer(aggregator)

        # 分析趋势
        trend = analyzer.analyze_trend("response_time", hours=24)

        # 检测异常
        anomalies = analyzer.detect_anomalies("error_rate")
    """

    def __init__(self, aggregator: MetricsAggregator):
        self._aggregator = aggregator

    def analyze_trend(
            self,
            name: str,
            hours: float = 24,
            window_minutes: int = 60
    ) -> Dict[str, Any]:
        """
        分析趋势

        Args:
            name: 指标名称
            hours: 分析时间范围
            window_minutes: 聚合窗口（分钟）

        Returns:
            趋势分析结果
        """
        end_time = time.time()
        start_time = end_time - hours * 3600
        window_seconds = window_minutes * 60

        # 获取时间序列数据
        points = self._aggregator._collector.get_points(name, start_time, end_time)
        if not points:
            return {'error': '无数据'}

        # 按窗口聚合
        windows = []
        current_start = start_time

        while current_start < end_time:
            window_end = current_start + window_seconds
            window_points = [p for p in points
                            if current_start <= p.timestamp < window_end]

            if window_points:
                values = [p.value for p in window_points]
                windows.append({
                    'timestamp': current_start + window_seconds / 2,
                    'avg': statistics.mean(values),
                    'count': len(values)
                })

            current_start = window_end

        if len(windows) < 2:
            return {'error': '数据不足'}

        # 计算趋势
        values = [w['avg'] for w in windows]

        # 简单线性回归
        n = len(values)
        x = list(range(n))
        x_mean = statistics.mean(x)
        y_mean = statistics.mean(values)

        numerator = sum((x[i] - x_mean) * (values[i] - y_mean) for i in range(n))
        denominator = sum((x[i] - x_mean) ** 2 for i in range(n))

        slope = numerator / denominator if denominator != 0 else 0

        # 趋势方向
        if slope > 0.01:
            direction = "上升"
        elif slope < -0.01:
            direction = "下降"
        else:
            direction = "稳定"

        # 波动性
        volatility = statistics.stdev(values) if len(values) > 1 else 0

        return {
            'metric': name,
            'period_hours': hours,
            'direction': direction,
            'slope': slope,
            'volatility': volatility,
            'current_avg': values[-1] if values else 0,
            'period_avg': y_mean,
            'period_min': min(values),
            'period_max': max(values),
            'data_points': len(points),
            'windows': len(windows)
        }

    def detect_anomalies(
            self,
            name: str,
            hours: float = 24,
            std_threshold: float = 2.0
    ) -> List[Dict[str, Any]]:
        """
        检测异常值

        Args:
            name: 指标名称
            hours: 检测时间范围
            std_threshold: 标准差阈值

        Returns:
            异常点列表
        """
        end_time = time.time()
        start_time = end_time - hours * 3600

        points = self._aggregator._collector.get_points(name, start_time, end_time)
        if len(points) < 10:
            return []

        values = [p.value for p in points]
        mean = statistics.mean(values)
        std = statistics.stdev(values) if len(values) > 1 else 0

        if std == 0:
            return []

        anomalies = []
        for point in points:
            z_score = abs(point.value - mean) / std
            if z_score > std_threshold:
                anomalies.append({
                    'timestamp': point.timestamp,
                    'value': point.value,
                    'z_score': z_score,
                    'deviation': point.value - mean
                })

        return anomalies

    def compare_periods(
            self,
            name: str,
            hours: float = 24
    ) -> Dict[str, Any]:
        """
        比较当前周期与前一周期

        Args:
            name: 指标名称
            hours: 周期长度

        Returns:
            比较结果
        """
        now = time.time()
        period_seconds = hours * 3600

        # 当前周期
        current = self._aggregator.aggregate(
            name,
            start_time=now - period_seconds,
            end_time=now
        ).get("all")

        # 前一周期
        previous = self._aggregator.aggregate(
            name,
            start_time=now - 2 * period_seconds,
            end_time=now - period_seconds
        ).get("all")

        if not current or not previous:
            return {'error': '数据不足'}

        # 计算变化
        def change_percent(curr, prev):
            if prev == 0:
                return 0
            return (curr - prev) / prev * 100

        return {
            'metric': name,
            'period_hours': hours,
            'current': {
                'count': current.count,
                'avg': current.avg,
                'p95': current.p95
            },
            'previous': {
                'count': previous.count,
                'avg': previous.avg,
                'p95': previous.p95
            },
            'change': {
                'count_pct': change_percent(current.count, previous.count),
                'avg_pct': change_percent(current.avg, previous.avg),
                'p95_pct': change_percent(current.p95, previous.p95)
            }
        }


# 全局实例
_collector: Optional[MetricsCollector] = None
_collector_lock = threading.Lock()


def get_metrics_collector() -> MetricsCollector:
    """获取全局指标收集器"""
    global _collector
    if _collector is None:
        with _collector_lock:
            if _collector is None:
                _collector = MetricsCollector()
    return _collector


def record_metric(name: str, value: float, **kwargs):
    """记录指标"""
    get_metrics_collector().record(name, value, **kwargs)


def generate_report(**kwargs) -> Dict[str, Any]:
    """生成报告"""
    collector = get_metrics_collector()
    aggregator = MetricsAggregator(collector)
    reporter = MetricsReporter(aggregator)
    return reporter.generate_report(**kwargs)


# 导出
__all__ = [
    'MetricType', 'AggregationType', 'MetricPoint', 'AggregatedMetric',
    'MetricAlert', 'ReportSection',
    'MetricsCollector', 'MetricsAggregator', 'MetricsReporter', 'TrendAnalyzer',
    'get_metrics_collector', 'record_metric', 'generate_report'
]


# 使用示例
if __name__ == '__main__':
    import random

    # 创建收集器
    collector = MetricsCollector()

    # 模拟数据
    print("生成模拟数据...")
    for i in range(100):
        collector.record(
            "http_requests",
            1,
            tags={"method": random.choice(["GET", "POST"])},
            metric_type=MetricType.COUNTER
        )
        collector.record(
            "response_time",
            random.uniform(0.1, 2.0),
            metric_type=MetricType.TIMER
        )
        collector.record(
            "error_rate",
            random.uniform(0, 0.1),
            metric_type=MetricType.GAUGE
        )
        time.sleep(0.01)

    # 聚合
    aggregator = MetricsAggregator(collector)
    metrics = aggregator.aggregate_all()

    print(f"\n收集到 {len(metrics)} 个指标:")
    for name, metric in metrics.items():
        print(f"  {name}: count={metric.count}, avg={metric.avg:.4f}, p95={metric.p95:.4f}")

    # 生成报告
    reporter = MetricsReporter(aggregator)

    # 添加告警
    reporter.add_alert(MetricAlert(
        name="响应时间告警",
        metric_name="response_time",
        condition="gt",
        threshold=1.5,
        aggregation=AggregationType.P95
    ))

    report = reporter.generate_report(title="测试报告", period_hours=1)
    print(f"\n报告概要:")
    print(f"  指标数: {report['summary']['total_metrics']}")
    print(f"  数据点: {report['summary']['total_data_points']}")
    print(f"  告警数: {len(report['alerts'])}")

    # 趋势分析
    analyzer = TrendAnalyzer(aggregator)
    trend = analyzer.analyze_trend("response_time", hours=1)
    print(f"\n趋势分析 (response_time):")
    print(f"  方向: {trend['direction']}")
    print(f"  波动性: {trend['volatility']:.4f}")

    # 导出
    reporter.export_text("test_report.txt", title="测试报告")
    print("\n报告已导出到 test_report.txt")
