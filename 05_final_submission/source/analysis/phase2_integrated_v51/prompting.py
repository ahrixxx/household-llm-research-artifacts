"""Preserve established data/schema enrichment; emit just one consolidated instruction set."""
from .citations import prepare_request as enrich
from .prompts import build

def prepare_request(request,env):
    # Compatibility enrichers also produce legacy prose. Only their structured data
    # and schema are retained; their concatenated prose is never sent to the model.
    prepared=enrich(request,env)
    prepared['system']=build(request['stage'])
    from .plan_feedback import add_feedback
    prepared = add_feedback(prepared,env)
    from .action_patch import prepare_request
    prepared = prepare_request(prepared)
    from .compact_input import compact_request
    return compact_request(prepared)
