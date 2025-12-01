
import time
import random
from strategies.long_box import LongBoxStrategy

def benchmark_strategy(num_strikes=50):
    # 1. Generate dummy data
    # Create 'num_strikes' strikes
    strikes = {}
    for i in range(num_strikes):
        strike_price = 1000 + (i * 100)
        # Random valid prices
        strikes[str(strike_price)] = {
            "Call_ob": {"bestLimits": [{"pMeOf": random.randint(10, 200), "pMeDem": random.randint(10, 200)}]},
            "Put_ob":  {"bestLimits": [{"pMeOf": random.randint(10, 200), "pMeDem": random.randint(10, 200)}]}
        }
    
    data = {"2025-12-30": strikes}
    
    strategy = LongBoxStrategy()
    
    # 2. Warmup
    strategy.find_best_opportunity(data)
    
    # 3. Measure
    start_time = time.perf_counter()
    strategy.find_best_opportunity(data)
    end_time = time.perf_counter()
    
    duration_ms = (end_time - start_time) * 1000
    print(f"Strikes: {num_strikes} | Combinations: {num_strikes*(num_strikes-1)//2} | Time: {duration_ms:.4f} ms")

if __name__ == "__main__":
    print("--- Benchmarking LongBoxStrategy ---")
    benchmark_strategy(20)
    benchmark_strategy(50)
    benchmark_strategy(100)
    benchmark_strategy(200)

