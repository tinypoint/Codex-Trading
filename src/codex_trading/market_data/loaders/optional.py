OPTIONAL_LOADERS = {
    "ccxt": "crypto",
    "akshare": "ashare",
    "tushare": "ashare",
    "futu": "broker-futu",
    "longbridge": "broker-longbridge",
}


def missing_optional_loader(source: str) -> str:
    extra = OPTIONAL_LOADERS[source]
    return f"Data source {source!r} requires optional extra codex-trading[{extra}]"
