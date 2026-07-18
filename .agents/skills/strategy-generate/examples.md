# Strategy Generate — Examples

## Example 1: A-share dual MA crossover (tushare)

User: "用000001.SZ做双均线金叉策略，短期5日长期20日，回测2024年"

Tool call sequence:
1. use `$strategy-generate` → 获得工作流指引
2. Codex built-in local file write("config.json") → 配置标的/日期/参数
   ```json
   {"source": "tushare", "codes": ["000001.SZ"], "start_date": "2024-01-01", "end_date": "2024-12-31", "initial_cash": 1000000, "commission": 0.001, "extra_fields": null}
   ```
3. Codex built-in local file write("code/signal_engine.py") → 双均线策略代码
4. Codex built-in shell (`"python -c \"import ast; ast.parse(open('code/signal_engine.py').read()); print('OK')\"") → AST 语法检查
5. backtest(run_dir=...) → 执行回测（引擎内置）
6. Codex built-in local file read("artifacts/metrics.csv") → 查看结果，按评审标准判断
7. (如需修复) Codex built-in local file edit("code/signal_engine.py", ...) → backtest → Codex built-in local file read

## Example 2: US stock RSI strategy (yfinance)

User: "Build RSI strategy on AAPL, buy when RSI<30 sell when RSI>70, backtest 2024"

Tool call sequence:
1. use `$strategy-generate` → 获得工作流指引
2. Codex built-in local file write("config.json") → 配置
   ```json
   {"source": "yfinance", "codes": ["AAPL.US"], "start_date": "2024-01-01", "end_date": "2024-12-31", "initial_cash": 1000000, "commission": 0.001, "extra_fields": null}
   ```
3. Codex built-in local file write("code/signal_engine.py") → RSI 策略代码
4. Codex built-in shell (`"python -c \"import ast; ast.parse(open('code/signal_engine.py').read()); print('OK')\"") → AST 检查
5. backtest(run_dir=...) → 执行回测（引擎内置）
6. Codex built-in local file read("artifacts/metrics.csv") → 查看结果
7. (如需修复) Codex built-in local file edit → backtest → Codex built-in local file read

## Example 3: Crypto trend strategy (okx)

User: "BTC-USDT趋势跟踪策略，回测2024年"

Tool call sequence:
1. use `$strategy-generate` → 获得工作流指引
2. Codex built-in local file write("config.json") → 配置
   ```json
   {"source": "okx", "codes": ["BTC-USDT"], "start_date": "2024-01-01", "end_date": "2024-12-31", "initial_cash": 1000000, "commission": 0.001, "extra_fields": null}
   ```
3. Codex built-in local file write("code/signal_engine.py") → 趋势策略代码
4. Codex built-in shell (`"python -c \"import ast; ast.parse(open('code/signal_engine.py').read()); print('OK')\"") → AST 检查
5. backtest(run_dir=...) → 执行回测（引擎内置）
6. Codex built-in local file read("artifacts/metrics.csv") → 查看结果
7. (如需修复) Codex built-in local file edit → backtest → Codex built-in local file read
