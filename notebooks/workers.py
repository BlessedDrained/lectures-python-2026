def cpu_task(n=10_000_000):
    total = 0
    for i in range(n):
        total += i * i
    return total

def tiny_task(x):
    return x * x
