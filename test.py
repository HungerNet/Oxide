from hungercore import utils
from calagoapi import Panel
from calagoapi.extensions import enable

utils.terminal.clear()
enable('minecraft')                      # adds panel.minecraft, sets process-wide defaults

with Panel(url='https://dash.hungernet.dev', api_key='c7sp_Gkf994sRJCWSp1xWzJbLvcUtdHwBfVkn2jYEMMxyBdX') as panel:
    server = panel.minecraft.getServer('75e88326-0ace-4866-af62-845493ccdced', bridge_url='https://api.hungersmp.com', bridge_token_id='root', bridge_token_secret='eacfdb7dac69686e4b9e7aa2bff4950f830f9357a6ef10b6c07276b0a5187967')

    if not server.isBridgeReachable():
        release = server.installBridge(minecraft_version='26.3', loader='fabric')
        print(f'Installed {release.filename} (HungerBridge {release.version_number})')

        server.restart()

        if server.waitForOnline(timeout=60):
            print(f'Server is online! Waiting for bridge...')

        if server.waitForBridge(timeout=180):
            server.bridge.log('Connection successful!', thread='TestPY', logger='Connect')
            print(f'Bridge is online! Bridge version: {server.bridge.getBridgeVersion()}')
            server.bridge.log('Closing, nothing left to do.', thread='TestPY', logger='Connect')

    else:
        print(f'Bridge already installed! Version: {server.bridge.getBridgeVersion()}')
        server.bridge.log('Bridge already installed!', logger='TestPY', level='warn')
