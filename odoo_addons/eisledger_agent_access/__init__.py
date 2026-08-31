from . import hooks


def post_init_hook(env):
    hooks.configure_agent_user(env)
