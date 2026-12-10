"""Fresh v44 inputs; no model, provider, budget or rollout is started here."""
from phase2_v24_mandatory_payment_20261119 import environments as base_environments
from phase2_etf_bridge_20261119 import Information
from phase2_integrated_v46.environment import Environment


def environments():
    info = Information()
    for pid, condition, profile, base_env in base_environments():
        env = Environment.wrap(base_env, info)
        yield pid, condition, env.public_profile(profile), env
