"""
工具模块单元测试

测试覆盖:
- 重试机制 (retry)
- 熔断器 (circuit_breaker)
- 对象池 (object_pool)
- 数据导出 (data_export)
- 指标报告 (metrics_report)
"""
import os
import sys
import time
import tempfile
import unittest
from unittest.mock import Mock, patch, MagicMock

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.retry import (
    BackoffStrategy, RetryConfig, Retrier, RetryContext, BatchRetrier,
    retry, retry_with_fallback, DelayCalculator, RetryError
)
from utils.circuit_breaker import (
    CircuitState, CircuitBreakerConfig, CircuitBreaker,
    CircuitBreakerRegistry, CircuitOpenError
)
from utils.object_pool import (
    PoolConfig, ObjectPool, SessionPool, SimpleObjectFactory
)
from utils.data_export import (
    ExportFormat, ExportConfig, DataExporter, DataImporter,
    DataFormatter, export_to_json, import_from_json
)
from utils.metrics_report import (
    MetricType, MetricsCollector, MetricsAggregator, MetricsReporter,
    TrendAnalyzer, AggregationType
)


class TestDelayCalculator(unittest.TestCase):
    """延迟计算器测试"""

    def test_constant_delay(self):
        """测试固定延迟"""
        config = RetryConfig(
            base_delay=1.0,
            backoff_strategy=BackoffStrategy.CONSTANT,
            jitter=False
        )
        delay1 = DelayCalculator.calculate(1, config)
        delay2 = DelayCalculator.calculate(2, config)
        delay3 = DelayCalculator.calculate(3, config)

        self.assertEqual(delay1, 1.0)
        self.assertEqual(delay2, 1.0)
        self.assertEqual(delay3, 1.0)

    def test_linear_delay(self):
        """测试线性延迟"""
        config = RetryConfig(
            base_delay=1.0,
            backoff_strategy=BackoffStrategy.LINEAR,
            jitter=False
        )
        delay1 = DelayCalculator.calculate(1, config)
        delay2 = DelayCalculator.calculate(2, config)
        delay3 = DelayCalculator.calculate(3, config)

        self.assertEqual(delay1, 1.0)
        self.assertEqual(delay2, 2.0)
        self.assertEqual(delay3, 3.0)

    def test_exponential_delay(self):
        """测试指数延迟"""
        config = RetryConfig(
            base_delay=1.0,
            backoff_strategy=BackoffStrategy.EXPONENTIAL,
            backoff_multiplier=2.0,
            jitter=False
        )
        delay1 = DelayCalculator.calculate(1, config)
        delay2 = DelayCalculator.calculate(2, config)
        delay3 = DelayCalculator.calculate(3, config)

        self.assertEqual(delay1, 1.0)
        self.assertEqual(delay2, 2.0)
        self.assertEqual(delay3, 4.0)

    def test_max_delay_limit(self):
        """测试最大延迟限制"""
        config = RetryConfig(
            base_delay=1.0,
            max_delay=5.0,
            backoff_strategy=BackoffStrategy.EXPONENTIAL,
            backoff_multiplier=2.0,
            jitter=False
        )
        delay = DelayCalculator.calculate(10, config)
        self.assertLessEqual(delay, 5.0)


class TestRetrier(unittest.TestCase):
    """重试器测试"""

    def test_success_on_first_try(self):
        """测试首次成功"""
        mock_func = Mock(return_value="success")
        config = RetryConfig(max_attempts=3)
        retrier = Retrier(config)

        result = retrier.execute(mock_func, "test_op")

        self.assertEqual(result, "success")
        mock_func.assert_called_once()

    def test_success_after_retry(self):
        """测试重试后成功"""
        mock_func = Mock(side_effect=[ValueError("fail"), "success"])
        config = RetryConfig(max_attempts=3, base_delay=0.01)
        retrier = Retrier(config)

        result = retrier.execute(mock_func, "test_op")

        self.assertEqual(result, "success")
        self.assertEqual(mock_func.call_count, 2)

    def test_all_retries_fail(self):
        """测试所有重试失败"""
        mock_func = Mock(side_effect=ValueError("always fail"))
        config = RetryConfig(max_attempts=3, base_delay=0.01)
        retrier = Retrier(config)

        with self.assertRaises(RetryError) as context:
            retrier.execute(mock_func, "test_op")

        self.assertEqual(context.exception.attempts, 3)
        self.assertEqual(mock_func.call_count, 3)

    def test_non_retryable_exception(self):
        """测试不可重试的异常"""
        mock_func = Mock(side_effect=KeyboardInterrupt())
        config = RetryConfig(
            max_attempts=3,
            non_retryable_exceptions=(KeyboardInterrupt,)
        )
        retrier = Retrier(config)

        with self.assertRaises(KeyboardInterrupt):
            retrier.execute(mock_func, "test_op")

        mock_func.assert_called_once()


class TestRetryDecorator(unittest.TestCase):
    """重试装饰器测试"""

    def test_retry_decorator_success(self):
        """测试装饰器成功场景"""
        call_count = {'value': 0}

        @retry(max_attempts=3, base_delay=0.01)
        def flaky_func():
            call_count['value'] += 1
            if call_count['value'] < 2:
                raise ConnectionError("fail")
            return "success"

        result = flaky_func()
        self.assertEqual(result, "success")
        self.assertEqual(call_count['value'], 2)

    def test_retry_with_fallback(self):
        """测试带降级的重试"""
        @retry_with_fallback(
            fallback=lambda: "fallback_value",
            max_attempts=2,
            base_delay=0.01
        )
        def always_fail():
            raise RuntimeError("fail")

        result = always_fail()
        self.assertEqual(result, "fallback_value")


class TestRetryContext(unittest.TestCase):
    """重试上下文测试"""

    def test_context_success(self):
        """测试上下文管理器成功"""
        with RetryContext(max_attempts=5, base_delay=0.01) as ctx:
            for attempt in ctx:
                if attempt >= 2:
                    ctx.success("done")
                else:
                    ctx.fail(ValueError("not yet"))

        self.assertTrue(ctx.succeeded)
        self.assertEqual(ctx.result, "done")
        self.assertEqual(ctx.attempt, 2)

    def test_context_all_fail(self):
        """测试上下文管理器全部失败"""
        with self.assertRaises(RetryError):
            with RetryContext(max_attempts=3, base_delay=0.01) as ctx:
                for attempt in ctx:
                    ctx.fail(ValueError("fail"))


class TestCircuitBreaker(unittest.TestCase):
    """熔断器测试"""

    def test_initial_state(self):
        """测试初始状态"""
        cb = CircuitBreaker("test")
        self.assertEqual(cb.state, CircuitState.CLOSED)
        self.assertTrue(cb.allow_request())

    def test_open_after_failures(self):
        """测试失败后开启熔断"""
        config = CircuitBreakerConfig(failure_threshold=3)
        cb = CircuitBreaker("test", config)

        # 记录3次失败
        for _ in range(3):
            cb.record_failure()

        self.assertEqual(cb.state, CircuitState.OPEN)
        self.assertFalse(cb.allow_request())

    def test_half_open_after_timeout(self):
        """测试超时后半开状态"""
        config = CircuitBreakerConfig(failure_threshold=2, timeout=0.1)
        cb = CircuitBreaker("test", config)

        # 触发熔断
        cb.record_failure()
        cb.record_failure()
        self.assertEqual(cb.state, CircuitState.OPEN)

        # 等待超时
        time.sleep(0.15)

        # 应该允许一个请求（半开状态）
        self.assertTrue(cb.allow_request())
        self.assertEqual(cb.state, CircuitState.HALF_OPEN)

    def test_close_after_success(self):
        """测试成功后关闭熔断"""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=1,
            timeout=0.1
        )
        cb = CircuitBreaker("test", config)

        # 触发熔断
        cb.record_failure()
        cb.record_failure()

        # 等待超时
        time.sleep(0.15)
        cb.allow_request()  # 进入半开状态

        # 记录成功
        cb.record_success()

        self.assertEqual(cb.state, CircuitState.CLOSED)

    def test_state_change_callback(self):
        """测试状态变更回调"""
        callback = Mock()
        config = CircuitBreakerConfig(failure_threshold=2)
        cb = CircuitBreaker("test", config, on_state_change=callback)

        cb.record_failure()
        cb.record_failure()

        callback.assert_called_once()
        args = callback.call_args[0]
        self.assertEqual(args[0], CircuitState.CLOSED)
        self.assertEqual(args[1], CircuitState.OPEN)


class TestCircuitBreakerRegistry(unittest.TestCase):
    """熔断器注册表测试"""

    def test_get_or_create(self):
        """测试获取或创建熔断器"""
        registry = CircuitBreakerRegistry()

        cb1 = registry.get_or_create("test1")
        cb2 = registry.get_or_create("test1")
        cb3 = registry.get_or_create("test2")

        self.assertIs(cb1, cb2)
        self.assertIsNot(cb1, cb3)

    def test_get_all_stats(self):
        """测试获取所有统计"""
        registry = CircuitBreakerRegistry()
        registry.get_or_create("cb1")
        registry.get_or_create("cb2")

        stats = registry.get_all_stats()

        self.assertIn("cb1", stats)
        self.assertIn("cb2", stats)


class TestObjectPool(unittest.TestCase):
    """对象池测试"""

    def test_borrow_and_return(self):
        """测试借用和归还"""
        factory = SimpleObjectFactory(lambda: {"id": time.time()})
        config = PoolConfig(min_size=1, max_size=5)
        pool = ObjectPool(factory, config)

        obj = pool.borrow()
        self.assertIsNotNone(obj)
        self.assertEqual(pool.active_count, 1)

        pool.return_obj(obj)
        self.assertEqual(pool.active_count, 0)
        self.assertGreater(pool.idle_count, 0)

    def test_max_size_limit(self):
        """测试最大大小限制"""
        factory = SimpleObjectFactory(lambda: {"id": time.time()})
        config = PoolConfig(min_size=0, max_size=2)
        pool = ObjectPool(factory, config)

        obj1 = pool.borrow()
        obj2 = pool.borrow()

        self.assertEqual(pool.active_count, 2)

        # 超出最大大小应该抛出异常或阻塞
        with self.assertRaises(Exception):
            pool.borrow(timeout=0.1)

    def test_context_manager(self):
        """测试上下文管理器"""
        factory = SimpleObjectFactory(lambda: {"id": time.time()})
        pool = ObjectPool(factory)

        with pool.acquire() as obj:
            self.assertIsNotNone(obj)
            self.assertEqual(pool.active_count, 1)

        # 退出后应该自动归还
        self.assertEqual(pool.active_count, 0)


class TestDataExporter(unittest.TestCase):
    """数据导出器测试"""

    def setUp(self):
        """设置测试数据"""
        self.test_data = [
            {'id': 1, 'name': 'Alice', 'score': 95.5},
            {'id': 2, 'name': 'Bob', 'score': 87.0},
            {'id': 3, 'name': 'Charlie', 'score': 92.3},
        ]
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        """清理临时文件"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_export_json(self):
        """测试JSON导出"""
        filepath = os.path.join(self.temp_dir, "test.json")
        exporter = DataExporter()

        result = exporter.to_json(self.test_data, filepath)

        self.assertTrue(result.success)
        self.assertEqual(result.rows_exported, 3)
        self.assertTrue(os.path.exists(filepath))

        # 验证内容
        import json
        with open(filepath, 'r', encoding='utf-8') as f:
            content = json.load(f)
        self.assertEqual(len(content['data']), 3)

    def test_export_csv(self):
        """测试CSV导出"""
        filepath = os.path.join(self.temp_dir, "test.csv")
        exporter = DataExporter()

        result = exporter.to_csv(self.test_data, filepath)

        self.assertTrue(result.success)
        self.assertEqual(result.rows_exported, 3)
        self.assertTrue(os.path.exists(filepath))

    def test_export_with_field_filter(self):
        """测试字段过滤"""
        filepath = os.path.join(self.temp_dir, "test_filter.json")
        config = ExportConfig(
            format=ExportFormat.JSON,
            fields=['id', 'name']
        )
        exporter = DataExporter()

        result = exporter.export(self.test_data, filepath, config)

        self.assertTrue(result.success)

        import json
        with open(filepath, 'r', encoding='utf-8') as f:
            content = json.load(f)
        self.assertNotIn('score', content['data'][0])

    def test_import_json(self):
        """测试JSON导入"""
        filepath = os.path.join(self.temp_dir, "import_test.json")

        # 先导出
        export_to_json(self.test_data, filepath)

        # 再导入
        imported = import_from_json(filepath)

        self.assertEqual(len(imported), 3)
        self.assertEqual(imported[0]['name'], 'Alice')


class TestDataFormatter(unittest.TestCase):
    """数据格式化器测试"""

    def test_format_currency(self):
        """测试货币格式化"""
        result = DataFormatter.format_currency(1234.56)
        self.assertEqual(result, "¥1,234.56")

        result = DataFormatter.format_currency(1234.56, "$")
        self.assertEqual(result, "$1,234.56")

    def test_format_percent(self):
        """测试百分比格式化"""
        result = DataFormatter.format_percent(0.125)
        self.assertEqual(result, "12.50%")

    def test_format_boolean(self):
        """测试布尔格式化"""
        self.assertEqual(DataFormatter.format_boolean(True), "是")
        self.assertEqual(DataFormatter.format_boolean(False), "否")
        self.assertEqual(DataFormatter.format_boolean(True, "Yes", "No"), "Yes")


class TestMetricsCollector(unittest.TestCase):
    """指标收集器测试"""

    def test_record_and_get(self):
        """测试记录和获取"""
        collector = MetricsCollector()

        collector.record("test_metric", 1.5)
        collector.record("test_metric", 2.5)
        collector.record("test_metric", 3.5)

        points = collector.get_points("test_metric")

        self.assertEqual(len(points), 3)
        self.assertEqual(points[0].value, 1.5)
        self.assertEqual(points[2].value, 3.5)

    def test_get_metric_names(self):
        """测试获取指标名称"""
        collector = MetricsCollector()

        collector.record("metric_a", 1)
        collector.record("metric_b", 2)
        collector.record("metric_c", 3)

        names = collector.get_metric_names()

        self.assertEqual(len(names), 3)
        self.assertIn("metric_a", names)
        self.assertIn("metric_b", names)
        self.assertIn("metric_c", names)

    def test_max_points_limit(self):
        """测试最大点数限制"""
        collector = MetricsCollector(max_points=5)

        for i in range(10):
            collector.record("test", i)

        points = collector.get_points("test")

        self.assertEqual(len(points), 5)
        # 应该保留最新的5个
        self.assertEqual(points[0].value, 5)
        self.assertEqual(points[4].value, 9)


class TestMetricsAggregator(unittest.TestCase):
    """指标聚合器测试"""

    def test_aggregate(self):
        """测试聚合"""
        collector = MetricsCollector()
        for value in [10, 20, 30, 40, 50]:
            collector.record("test", value)

        aggregator = MetricsAggregator(collector)
        result = aggregator.aggregate("test")

        self.assertIn("all", result)
        metric = result["all"]

        self.assertEqual(metric.count, 5)
        self.assertEqual(metric.sum_value, 150)
        self.assertEqual(metric.avg, 30)
        self.assertEqual(metric.min_value, 10)
        self.assertEqual(metric.max_value, 50)

    def test_percentiles(self):
        """测试百分位数"""
        collector = MetricsCollector()
        for i in range(1, 101):  # 1-100
            collector.record("test", i)

        aggregator = MetricsAggregator(collector)
        result = aggregator.aggregate("test")
        metric = result["all"]

        # P50应该接近50
        self.assertAlmostEqual(metric.p50, 50, delta=1)
        # P90应该接近90
        self.assertAlmostEqual(metric.p90, 90, delta=1)
        # P99应该接近99
        self.assertAlmostEqual(metric.p99, 99, delta=1)


class TestTrendAnalyzer(unittest.TestCase):
    """趋势分析器测试"""

    def test_analyze_trend_upward(self):
        """测试上升趋势"""
        collector = MetricsCollector()
        # 模拟上升趋势
        base_time = time.time()
        for i in range(10):
            collector.record("test", i * 10, timestamp=base_time + i)

        aggregator = MetricsAggregator(collector)
        analyzer = TrendAnalyzer(aggregator)

        result = analyzer.analyze_trend("test", hours=1)

        self.assertEqual(result['direction'], "上升")
        self.assertGreater(result['slope'], 0)

    def test_detect_anomalies(self):
        """测试异常检测"""
        collector = MetricsCollector()
        # 正常值
        for i in range(20):
            collector.record("test", 100)
        # 异常值
        collector.record("test", 1000)

        aggregator = MetricsAggregator(collector)
        analyzer = TrendAnalyzer(aggregator)

        anomalies = analyzer.detect_anomalies("test", hours=1, std_threshold=2.0)

        self.assertGreater(len(anomalies), 0)
        # 异常值应该被检测到
        self.assertEqual(anomalies[0]['value'], 1000)


if __name__ == '__main__':
    # 创建测试套件
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # 添加所有测试类
    suite.addTests(loader.loadTestsFromTestCase(TestDelayCalculator))
    suite.addTests(loader.loadTestsFromTestCase(TestRetrier))
    suite.addTests(loader.loadTestsFromTestCase(TestRetryDecorator))
    suite.addTests(loader.loadTestsFromTestCase(TestRetryContext))
    suite.addTests(loader.loadTestsFromTestCase(TestCircuitBreaker))
    suite.addTests(loader.loadTestsFromTestCase(TestCircuitBreakerRegistry))
    suite.addTests(loader.loadTestsFromTestCase(TestObjectPool))
    suite.addTests(loader.loadTestsFromTestCase(TestDataExporter))
    suite.addTests(loader.loadTestsFromTestCase(TestDataFormatter))
    suite.addTests(loader.loadTestsFromTestCase(TestMetricsCollector))
    suite.addTests(loader.loadTestsFromTestCase(TestMetricsAggregator))
    suite.addTests(loader.loadTestsFromTestCase(TestTrendAnalyzer))

    # 运行测试
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # 输出汇总
    print("\n" + "=" * 60)
    print(f"测试完成: {result.testsRun} 个测试")
    print(f"成功: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"失败: {len(result.failures)}")
    print(f"错误: {len(result.errors)}")
    print("=" * 60)
