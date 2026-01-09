"""
数据导出工具模块

提供:
1. 多格式数据导出 (JSON, CSV, Excel, TXT)
2. 数据导入功能
3. 数据转换和格式化
4. 批量导出支持

使用场景:
- 导出账户数据
- 导出同步报告
- 数据备份
- 数据迁移
"""
import os
import csv
import json
import time
import threading
from typing import Dict, List, Any, Optional, Union, Callable, Type
from dataclasses import dataclass, field, asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from abc import ABC, abstractmethod
from enum import Enum
from utils.logger import get_logger

logger = get_logger('data_export')


class ExportFormat(Enum):
    """导出格式"""
    JSON = "json"
    CSV = "csv"
    TXT = "txt"
    HTML = "html"


@dataclass
class ExportConfig:
    """导出配置"""
    format: ExportFormat = ExportFormat.JSON
    encoding: str = "utf-8"
    include_headers: bool = True
    include_timestamp: bool = True
    indent: int = 2  # JSON缩进
    delimiter: str = ","  # CSV分隔符
    line_ending: str = "\n"
    max_rows: int = 0  # 0表示不限制
    fields: List[str] = None  # 要导出的字段，None表示全部
    field_mapping: Dict[str, str] = None  # 字段映射 {原名: 新名}
    formatters: Dict[str, Callable[[Any], str]] = None  # 字段格式化器


@dataclass
class ImportConfig:
    """导入配置"""
    encoding: str = "utf-8"
    skip_header: bool = True
    delimiter: str = ","
    field_mapping: Dict[str, str] = None  # 字段映射 {文件列: 目标字段}
    type_converters: Dict[str, Callable[[str], Any]] = None  # 类型转换器


@dataclass
class ExportResult:
    """导出结果"""
    success: bool
    filepath: str = ""
    rows_exported: int = 0
    file_size: int = 0
    duration_ms: float = 0
    error: str = ""


class DataFormatter:
    """数据格式化器"""

    @staticmethod
    def format_datetime(value: Any) -> str:
        """格式化日期时间"""
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(value, (int, float)):
            return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M:%S")
        return str(value)

    @staticmethod
    def format_date(value: Any) -> str:
        """格式化日期"""
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d")
        elif isinstance(value, (int, float)):
            return datetime.fromtimestamp(value).strftime("%Y-%m-%d")
        return str(value)

    @staticmethod
    def format_currency(value: Any, symbol: str = "¥") -> str:
        """格式化货币"""
        if isinstance(value, (int, float)):
            return f"{symbol}{value:,.2f}"
        return str(value)

    @staticmethod
    def format_percent(value: Any, decimals: int = 2) -> str:
        """格式化百分比"""
        if isinstance(value, (int, float)):
            return f"{value * 100:.{decimals}f}%"
        return str(value)

    @staticmethod
    def format_number(value: Any, decimals: int = 2) -> str:
        """格式化数字"""
        if isinstance(value, (int, float)):
            return f"{value:,.{decimals}f}"
        return str(value)

    @staticmethod
    def format_boolean(value: Any, true_text: str = "是", false_text: str = "否") -> str:
        """格式化布尔值"""
        return true_text if value else false_text


class BaseExporter(ABC):
    """导出器基类"""

    def __init__(self, config: ExportConfig = None):
        self.config = config or ExportConfig()

    @abstractmethod
    def export(self, data: List[Dict], filepath: str) -> ExportResult:
        """导出数据"""
        pass

    def _prepare_data(self, data: List[Dict]) -> List[Dict]:
        """准备导出数据"""
        if not data:
            return []

        result = []
        config = self.config

        for row in data:
            # 转换dataclass
            if is_dataclass(row) and not isinstance(row, dict):
                row = asdict(row)

            # 字段过滤
            if config.fields:
                row = {k: v for k, v in row.items() if k in config.fields}

            # 字段映射
            if config.field_mapping:
                row = {
                    config.field_mapping.get(k, k): v
                    for k, v in row.items()
                }

            # 字段格式化
            if config.formatters:
                for field, formatter in config.formatters.items():
                    if field in row:
                        try:
                            row[field] = formatter(row[field])
                        except Exception:
                            pass

            result.append(row)

            # 行数限制
            if config.max_rows > 0 and len(result) >= config.max_rows:
                break

        return result

    def _get_headers(self, data: List[Dict]) -> List[str]:
        """获取表头"""
        if not data:
            return []

        # 收集所有键
        headers = []
        seen = set()
        for row in data:
            for key in row.keys():
                if key not in seen:
                    headers.append(key)
                    seen.add(key)

        return headers


class JsonExporter(BaseExporter):
    """JSON导出器"""

    def export(self, data: List[Dict], filepath: str) -> ExportResult:
        start = time.perf_counter()

        try:
            prepared = self._prepare_data(data)

            # 构建导出结构
            export_data = {
                'data': prepared,
                'count': len(prepared)
            }

            if self.config.include_timestamp:
                export_data['exported_at'] = datetime.now().isoformat()

            # 写入文件
            with open(filepath, 'w', encoding=self.config.encoding) as f:
                json.dump(
                    export_data, f,
                    ensure_ascii=False,
                    indent=self.config.indent
                )

            file_size = os.path.getsize(filepath)

            return ExportResult(
                success=True,
                filepath=filepath,
                rows_exported=len(prepared),
                file_size=file_size,
                duration_ms=(time.perf_counter() - start) * 1000
            )

        except Exception as e:
            logger.error(f"JSON导出失败: {e}")
            return ExportResult(
                success=False,
                error=str(e),
                duration_ms=(time.perf_counter() - start) * 1000
            )


class CsvExporter(BaseExporter):
    """CSV导出器"""

    def export(self, data: List[Dict], filepath: str) -> ExportResult:
        start = time.perf_counter()

        try:
            prepared = self._prepare_data(data)
            if not prepared:
                return ExportResult(
                    success=True,
                    filepath=filepath,
                    rows_exported=0,
                    duration_ms=(time.perf_counter() - start) * 1000
                )

            headers = self._get_headers(prepared)

            with open(
                    filepath, 'w',
                    encoding=self.config.encoding,
                    newline=''
            ) as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=headers,
                    delimiter=self.config.delimiter
                )

                if self.config.include_headers:
                    writer.writeheader()

                writer.writerows(prepared)

            file_size = os.path.getsize(filepath)

            return ExportResult(
                success=True,
                filepath=filepath,
                rows_exported=len(prepared),
                file_size=file_size,
                duration_ms=(time.perf_counter() - start) * 1000
            )

        except Exception as e:
            logger.error(f"CSV导出失败: {e}")
            return ExportResult(
                success=False,
                error=str(e),
                duration_ms=(time.perf_counter() - start) * 1000
            )


class TxtExporter(BaseExporter):
    """文本导出器"""

    def export(self, data: List[Dict], filepath: str) -> ExportResult:
        start = time.perf_counter()

        try:
            prepared = self._prepare_data(data)
            if not prepared:
                return ExportResult(
                    success=True,
                    filepath=filepath,
                    rows_exported=0,
                    duration_ms=(time.perf_counter() - start) * 1000
                )

            headers = self._get_headers(prepared)

            # 计算列宽
            col_widths = {}
            for header in headers:
                col_widths[header] = len(str(header))
                for row in prepared:
                    val = str(row.get(header, ''))
                    col_widths[header] = max(col_widths[header], len(val))

            lines = []

            # 添加时间戳
            if self.config.include_timestamp:
                lines.append(f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                lines.append(f"数据量: {len(prepared)} 条")
                lines.append("")

            # 表头
            if self.config.include_headers:
                header_line = " | ".join(
                    str(h).ljust(col_widths[h]) for h in headers
                )
                lines.append(header_line)
                lines.append("-" * len(header_line))

            # 数据行
            for row in prepared:
                row_line = " | ".join(
                    str(row.get(h, '')).ljust(col_widths[h]) for h in headers
                )
                lines.append(row_line)

            # 写入
            content = self.config.line_ending.join(lines)
            with open(filepath, 'w', encoding=self.config.encoding) as f:
                f.write(content)

            file_size = os.path.getsize(filepath)

            return ExportResult(
                success=True,
                filepath=filepath,
                rows_exported=len(prepared),
                file_size=file_size,
                duration_ms=(time.perf_counter() - start) * 1000
            )

        except Exception as e:
            logger.error(f"TXT导出失败: {e}")
            return ExportResult(
                success=False,
                error=str(e),
                duration_ms=(time.perf_counter() - start) * 1000
            )


class HtmlExporter(BaseExporter):
    """HTML导出器"""

    def export(self, data: List[Dict], filepath: str) -> ExportResult:
        start = time.perf_counter()

        try:
            prepared = self._prepare_data(data)
            headers = self._get_headers(prepared) if prepared else []

            html_parts = [
                '<!DOCTYPE html>',
                '<html>',
                '<head>',
                '<meta charset="utf-8">',
                '<title>数据导出</title>',
                '<style>',
                'body { font-family: Arial, sans-serif; margin: 20px; }',
                'table { border-collapse: collapse; width: 100%; }',
                'th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }',
                'th { background-color: #4CAF50; color: white; }',
                'tr:nth-child(even) { background-color: #f2f2f2; }',
                'tr:hover { background-color: #ddd; }',
                '.meta { color: #666; margin-bottom: 20px; }',
                '</style>',
                '</head>',
                '<body>',
            ]

            # 元信息
            if self.config.include_timestamp:
                html_parts.extend([
                    '<div class="meta">',
                    f'<p>导出时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>',
                    f'<p>数据量: {len(prepared)} 条</p>',
                    '</div>',
                ])

            # 表格
            html_parts.append('<table>')

            # 表头
            if self.config.include_headers and headers:
                html_parts.append('<thead><tr>')
                for header in headers:
                    html_parts.append(f'<th>{self._escape_html(header)}</th>')
                html_parts.append('</tr></thead>')

            # 数据
            html_parts.append('<tbody>')
            for row in prepared:
                html_parts.append('<tr>')
                for header in headers:
                    value = row.get(header, '')
                    html_parts.append(f'<td>{self._escape_html(str(value))}</td>')
                html_parts.append('</tr>')
            html_parts.append('</tbody>')

            html_parts.extend([
                '</table>',
                '</body>',
                '</html>'
            ])

            content = '\n'.join(html_parts)

            with open(filepath, 'w', encoding=self.config.encoding) as f:
                f.write(content)

            file_size = os.path.getsize(filepath)

            return ExportResult(
                success=True,
                filepath=filepath,
                rows_exported=len(prepared),
                file_size=file_size,
                duration_ms=(time.perf_counter() - start) * 1000
            )

        except Exception as e:
            logger.error(f"HTML导出失败: {e}")
            return ExportResult(
                success=False,
                error=str(e),
                duration_ms=(time.perf_counter() - start) * 1000
            )

    @staticmethod
    def _escape_html(text: str) -> str:
        """转义HTML特殊字符"""
        return (text
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
                .replace('"', '&quot;')
                .replace("'", '&#39;'))


class DataExporter:
    """
    数据导出管理器

    统一的数据导出接口

    使用示例:
        exporter = DataExporter()

        # 导出JSON
        result = exporter.export(
            data,
            "output.json",
            ExportConfig(format=ExportFormat.JSON)
        )

        # 快捷导出
        exporter.to_json(data, "output.json")
        exporter.to_csv(data, "output.csv")
        exporter.to_html(data, "output.html")
    """

    _exporters = {
        ExportFormat.JSON: JsonExporter,
        ExportFormat.CSV: CsvExporter,
        ExportFormat.TXT: TxtExporter,
        ExportFormat.HTML: HtmlExporter,
    }

    def export(
            self,
            data: List[Dict],
            filepath: str,
            config: ExportConfig = None
    ) -> ExportResult:
        """
        导出数据

        Args:
            data: 要导出的数据
            filepath: 输出文件路径
            config: 导出配置

        Returns:
            导出结果
        """
        config = config or ExportConfig()

        # 根据文件扩展名自动选择格式
        if config.format is None:
            ext = Path(filepath).suffix.lower().lstrip('.')
            format_map = {
                'json': ExportFormat.JSON,
                'csv': ExportFormat.CSV,
                'txt': ExportFormat.TXT,
                'html': ExportFormat.HTML,
                'htm': ExportFormat.HTML,
            }
            config.format = format_map.get(ext, ExportFormat.JSON)

        # 获取导出器
        exporter_class = self._exporters.get(config.format)
        if not exporter_class:
            return ExportResult(
                success=False,
                error=f"不支持的导出格式: {config.format}"
            )

        # 确保目录存在
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)

        # 执行导出
        exporter = exporter_class(config)
        result = exporter.export(data, filepath)

        if result.success:
            logger.info(
                f"数据导出成功: {filepath} "
                f"({result.rows_exported} 行, {result.file_size} 字节)"
            )

        return result

    def to_json(self, data: List[Dict], filepath: str, **kwargs) -> ExportResult:
        """导出为JSON"""
        config = ExportConfig(format=ExportFormat.JSON, **kwargs)
        return self.export(data, filepath, config)

    def to_csv(self, data: List[Dict], filepath: str, **kwargs) -> ExportResult:
        """导出为CSV"""
        config = ExportConfig(format=ExportFormat.CSV, **kwargs)
        return self.export(data, filepath, config)

    def to_txt(self, data: List[Dict], filepath: str, **kwargs) -> ExportResult:
        """导出为TXT"""
        config = ExportConfig(format=ExportFormat.TXT, **kwargs)
        return self.export(data, filepath, config)

    def to_html(self, data: List[Dict], filepath: str, **kwargs) -> ExportResult:
        """导出为HTML"""
        config = ExportConfig(format=ExportFormat.HTML, **kwargs)
        return self.export(data, filepath, config)


class DataImporter:
    """
    数据导入器

    使用示例:
        importer = DataImporter()

        # 导入JSON
        data = importer.from_json("input.json")

        # 导入CSV
        data = importer.from_csv("input.csv", config)
    """

    def from_json(
            self,
            filepath: str,
            config: ImportConfig = None
    ) -> List[Dict]:
        """从JSON导入"""
        config = config or ImportConfig()

        try:
            with open(filepath, 'r', encoding=config.encoding) as f:
                content = json.load(f)

            # 支持多种JSON结构
            if isinstance(content, list):
                data = content
            elif isinstance(content, dict):
                if 'data' in content:
                    data = content['data']
                else:
                    data = [content]
            else:
                data = []

            # 字段映射
            if config.field_mapping:
                data = [
                    {config.field_mapping.get(k, k): v for k, v in row.items()}
                    for row in data
                ]

            logger.info(f"从JSON导入 {len(data)} 条数据: {filepath}")
            return data

        except Exception as e:
            logger.error(f"JSON导入失败: {e}")
            return []

    def from_csv(
            self,
            filepath: str,
            config: ImportConfig = None
    ) -> List[Dict]:
        """从CSV导入"""
        config = config or ImportConfig()

        try:
            data = []

            with open(filepath, 'r', encoding=config.encoding, newline='') as f:
                reader = csv.DictReader(f, delimiter=config.delimiter)

                for row in reader:
                    # 字段映射
                    if config.field_mapping:
                        row = {
                            config.field_mapping.get(k, k): v
                            for k, v in row.items()
                        }

                    # 类型转换
                    if config.type_converters:
                        for field, converter in config.type_converters.items():
                            if field in row:
                                try:
                                    row[field] = converter(row[field])
                                except Exception:
                                    pass

                    data.append(row)

            logger.info(f"从CSV导入 {len(data)} 条数据: {filepath}")
            return data

        except Exception as e:
            logger.error(f"CSV导入失败: {e}")
            return []


# 便捷函数

def export_to_json(data: List[Dict], filepath: str, **kwargs) -> ExportResult:
    """导出到JSON文件"""
    return DataExporter().to_json(data, filepath, **kwargs)


def export_to_csv(data: List[Dict], filepath: str, **kwargs) -> ExportResult:
    """导出到CSV文件"""
    return DataExporter().to_csv(data, filepath, **kwargs)


def export_to_html(data: List[Dict], filepath: str, **kwargs) -> ExportResult:
    """导出到HTML文件"""
    return DataExporter().to_html(data, filepath, **kwargs)


def import_from_json(filepath: str) -> List[Dict]:
    """从JSON文件导入"""
    return DataImporter().from_json(filepath)


def import_from_csv(filepath: str, **kwargs) -> List[Dict]:
    """从CSV文件导入"""
    config = ImportConfig(**kwargs) if kwargs else None
    return DataImporter().from_csv(filepath, config)


# 导出
__all__ = [
    'ExportFormat', 'ExportConfig', 'ImportConfig', 'ExportResult',
    'DataFormatter', 'BaseExporter',
    'JsonExporter', 'CsvExporter', 'TxtExporter', 'HtmlExporter',
    'DataExporter', 'DataImporter',
    'export_to_json', 'export_to_csv', 'export_to_html',
    'import_from_json', 'import_from_csv'
]


# 使用示例
if __name__ == '__main__':
    # 测试数据
    test_data = [
        {
            'id': 1,
            'name': '张三',
            'email': 'zhangsan@example.com',
            'balance': 1234.56,
            'created_at': time.time() - 86400,
            'active': True
        },
        {
            'id': 2,
            'name': '李四',
            'email': 'lisi@example.com',
            'balance': 9876.54,
            'created_at': time.time() - 3600,
            'active': False
        },
        {
            'id': 3,
            'name': '王五',
            'email': 'wangwu@example.com',
            'balance': 5555.55,
            'created_at': time.time(),
            'active': True
        }
    ]

    # 创建导出器
    exporter = DataExporter()

    # 导出各种格式
    print("=" * 50)
    print("数据导出测试")
    print("=" * 50)

    # JSON
    result = exporter.to_json(test_data, "test_export.json")
    print(f"JSON: {result.success}, 行数: {result.rows_exported}, 大小: {result.file_size}")

    # CSV
    result = exporter.to_csv(test_data, "test_export.csv")
    print(f"CSV:  {result.success}, 行数: {result.rows_exported}, 大小: {result.file_size}")

    # TXT
    result = exporter.to_txt(test_data, "test_export.txt")
    print(f"TXT:  {result.success}, 行数: {result.rows_exported}, 大小: {result.file_size}")

    # HTML
    result = exporter.to_html(test_data, "test_export.html")
    print(f"HTML: {result.success}, 行数: {result.rows_exported}, 大小: {result.file_size}")

    # 带格式化的导出
    print("\n带格式化的导出:")
    config = ExportConfig(
        format=ExportFormat.CSV,
        fields=['name', 'balance', 'created_at', 'active'],
        field_mapping={'name': '姓名', 'balance': '余额', 'created_at': '创建时间', 'active': '状态'},
        formatters={
            '余额': lambda x: DataFormatter.format_currency(x),
            '创建时间': lambda x: DataFormatter.format_datetime(x),
            '状态': lambda x: DataFormatter.format_boolean(x)
        }
    )
    result = exporter.export(test_data, "test_export_formatted.csv", config)
    print(f"格式化CSV: {result.success}")

    # 导入测试
    print("\n" + "=" * 50)
    print("数据导入测试")
    print("=" * 50)

    importer = DataImporter()
    imported = importer.from_json("test_export.json")
    print(f"从JSON导入: {len(imported)} 条")

    imported = importer.from_csv("test_export.csv")
    print(f"从CSV导入: {len(imported)} 条")

    # 清理测试文件
    for f in ['test_export.json', 'test_export.csv', 'test_export.txt',
              'test_export.html', 'test_export_formatted.csv']:
        try:
            os.remove(f)
        except:
            pass

    print("\n测试完成!")
