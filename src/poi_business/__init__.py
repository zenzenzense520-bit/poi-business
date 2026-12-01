def main() -> int:
    """主入口：如果无参数则显示帮助，否则委托到 analysis 模块。"""
    import sys

    # 如果没有参数，调用分析工具的完整流程
    if len(sys.argv) == 1:
        from .analysis import main as analysis_main
        return analysis_main()

    # 否则传递参数给分析工具
    from .analysis import main as analysis_main
    return analysis_main()
