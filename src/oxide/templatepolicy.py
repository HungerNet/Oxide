from mapres import MapResolver


TEMPLATE_POLICY = {
    'config': {'gives': True, 'receives': False},
    'logging': {'gives': True, 'receives': True},
    'messages': {'gives': True, 'receives': True},
    'profiles': {'gives': True, 'receives': False},
}


def getTemplateSources(config=None, logging=None, messages=None, profiles=None):
    configured_maps = {
        'config': config,
        'logging': logging,
        'messages': messages,
        'profiles': profiles,
    }
    return [
        map_
        for name, map_ in configured_maps.items()
        if TEMPLATE_POLICY[name]['gives'] and map_ is not None
    ]


def resolveTemplate(receiver, template, sources, *, resolver=None, **context):
    policy = TEMPLATE_POLICY.get(receiver)
    if policy is None:
        raise ValueError(f'Unknown template receiver: {receiver}')
    if not policy['receives'] or not isinstance(template, str):
        return template

    resolver = resolver or MapResolver()
    return resolver.res(template, extra_maps=sources, **context)