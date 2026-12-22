from zoneinfo import ZoneInfo

from calagoapi_minecraft import MinecraftServer
from hungercore import MessageRouter
from mapres import MapResolver, maps

from .settings import settings
from .templatepolicy import (
    getServerContext,
    getTemplateSources,
    resolveTemplate,
    withCallArguments,
)


class Router:
    def __init__(self, server: MinecraftServer, server_config=None, evaluation_profile=None):
        self.config = settings.config
        self.logging = settings.logging
        self.messages = settings.messages
        self.evaluation = evaluation_profile
        self.watcher = evaluation_profile

        self.resolver = MapResolver()
        self.res = self.resolver.res
        self.tz = ZoneInfo(self.logging.timezone)

        template_sources = getTemplateSources(
            self.config,
            self.logging,
            self.messages,
            evaluation_profile,
        )
        common_maps = [
            *withCallArguments([getServerContext(server_config), *template_sources]),
            maps.time(self.logging.timezone),
            maps.math,
            maps.strings,
        ]
        common_maps = [map_ for map_ in common_maps if map_ is not None]
        logger_name = resolveTemplate(
            'logging',
            self.logging.logger_name or 'Oxide',
            common_maps,
            resolver=self.resolver,
        )
        servers = [server]

        self.router = MessageRouter(
            name=logger_name,
            Servers=servers,
            log_path=self.logging.log_path,
            info_prefix=self.logging.info_prefix,
            warn_prefix=self.logging.warn_prefix,
            error_prefix=self.logging.error_prefix,
            common_maps=common_maps,
            origin_maps=[maps.ascii_colors],
            destination_maps=[maps.ascii_colors],
            broadcast_maps=[maps.mc_colors],
            file_maps=[maps.strip_colors],
            prefix_maps=[maps.ascii_colors],
            file_prefix='[{{display_name}}/{{oxide_id}}] ',
            buffer_enabled=True,
            origin_output=True,
        )

        self.router.registerLevel(
            name='debug',
            prefix=self.logging.debug_prefix,
            file_method='debug',
            routes=['origin'],
        )
        self.router.registerLevel(
            name='fatal',
            prefix=self.logging.fatal_prefix,
            file_method='fatal',
            routes=['origin'],
        )

        self.info = self.router.info
        self.warn = self.router.warn
        self.error = self.router.error
        self.fatal = self.router.fatal
        self.origin = self.router.origin
        self.destination = self.router.destination

    def broadcast(self, text, **context):
        # MessageRouter adds its own '[Oxide] ' prefix unless one is given.
        if '{{prefix}}' in text:
            context['prefix'] = ''
        return self.router.broadcast(text, **context)

    def debug(self, text, **context):
        if self.logging.debug:
            self.router.debug(text, **context)
