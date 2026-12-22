from mapres import MapResolver, datamap, syntax


TEMPLATE_POLICY = {
    'config': {'gives': True, 'receives': False},
    'logging': {'gives': True, 'receives': True},
    'messages': {'gives': True, 'receives': True},
    'profiles': {'gives': True, 'receives': False},
}


@datamap.braces
class ServerContext:
    display_name: str = 'Oxide'
    oxide_id: str = 'unknown'
    server_name: str = 'Oxide'
    server_id: str = ''
    server_domain: str = ''
    server_port: int = 25565
    bridge_url: str = ''


def getServerContext(server_config=None):
    if server_config is None:
        return ServerContext()
    return ServerContext(
        display_name=server_config.display_name,
        oxide_id=server_config.oxide_id,
        server_name=server_config.display_name,
        server_id=server_config.server_id,
        server_domain=server_config.server_ip,
        server_port=server_config.server_port,
        bridge_url=server_config.bridge_url,
    )


class CallArguments:
    '''Lets functions such as $(upper(oxide_id)) read a map whose own syntax is {{field}}.'''

    __syntax__ = syntax.paren_dollars

    def __init__(self, source):
        self.source = source

    def as_map(self):
        return self.source.as_map()


def withCallArguments(sources):
    return [*sources, *(CallArguments(source) for source in sources)]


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