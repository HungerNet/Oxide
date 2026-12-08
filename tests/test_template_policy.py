from mapres import datamap

from oxide.templatepolicy import TEMPLATE_POLICY, getTemplateSources, resolveTemplate


@datamap.braces
class GlobalConfigMap:
    brand_name: str = 'Oxide'


@datamap.braces(recursive=True)
class MessageMap:
    prefix: str = '[{{brand_name}}]'


@datamap.braces
class ProfileMap:
    threshold_ram: float = 6.0


def testConfigTemplatePolicyMatchesOxideReceiversAndProviders():
    assert TEMPLATE_POLICY == {
        'config': {'gives': True, 'receives': False},
        'logging': {'gives': True, 'receives': True},
        'messages': {'gives': True, 'receives': True},
        'profiles': {'gives': True, 'receives': False},
    }


def testTemplateSourcesIncludeEveryAllowedProvider():
    source_maps = [object(), object(), object(), object()]

    assert getTemplateSources(*source_maps) == source_maps


def testAllowedTemplatesResolveValuesFromConfigMessagesAndProfiles():
    source_maps = getTemplateSources(
        config=GlobalConfigMap(),
        messages=MessageMap(),
        profiles=ProfileMap(),
    )

    assert resolveTemplate('logging', '{{brand_name}}', source_maps) == 'Oxide'
    assert resolveTemplate('messages', '{{prefix}}', source_maps) == '[Oxide]'
    assert resolveTemplate('messages', '{{threshold_ram}}', source_maps) == '6.0'
    assert resolveTemplate('config', '{{brand_name}}', source_maps) == '{{brand_name}}'
    assert resolveTemplate('profiles', '{{threshold_ram}}', source_maps) == '{{threshold_ram}}'