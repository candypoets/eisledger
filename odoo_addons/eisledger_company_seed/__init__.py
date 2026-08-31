from . import hooks


def post_init_hook(env):
    hooks.seed_company(env)
