from cv import store


def define_env(env):
    for name, records in store.load().items():
        env.variables[name] = records
