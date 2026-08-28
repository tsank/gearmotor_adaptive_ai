from backend.demo import healthcheck


if __name__ == "__main__":
    for name, status in healthcheck().items():
        print(f"{status} {name}")
