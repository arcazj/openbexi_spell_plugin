[CmdletBinding()]
param(
    [ValidateSet('full','deadlines','recovery')][string]$Suite='full',
    [string]$BrowserWheels='F:\openbexi-builds\qualification-20261122\public-launch\browser-wheels'
)
$spell=(Resolve-Path (Join-Path $PSScriptRoot '../../../..')).Path
$ide=Join-Path (Split-Path -Parent $spell) 'openbexi_ide'
$report=(New-Item -ItemType Directory -Force (Join-Path $ide '.qualification/delivery-foundation')).FullName
$cases=@{
    full=@('server/tests')
    deadlines=@('server/tests/test_driver_deadline_heartbeats.py',
        'server/tests/test_native_bridge_lifecycle.py::test_blocked_pipe_write_has_deadline_and_cannot_be_repeated',
        'server/tests/test_native_driver.py::test_three_ten_request_bursts_keep_original_receipts_and_no_busy_loss',
        'server/tests/test_native_driver.py::test_ten_pending_receipts_bound_eleventh_rpc_without_effect',
        'server/tests/test_native_driver.py::test_handoff_between_real_stages_fences_original_rpc_and_retains_owner')
    recovery=@('server/tests/test_portal_dispatch_recovery.py','server/tests/test_browser_workspace.py','server/tests/test_portal_admission.py')
}
$runner='sha256:509e910592dedece1d466431dff3decbcca4aca3b827ca99ada8d8ffa55bc9a8'
$settings=@('--rm','--network','none','-v',"${spell}:/work:ro",'-v',"${ide}:/ide:ro",'-v',"${BrowserWheels}:/wheels:ro",
    '-v',"${report}:/receipts",'--tmpfs','/work/.qualification:rw,mode=1777','-w','/work',
    '-e','GIT_CONFIG_COUNT=2','-e','GIT_CONFIG_KEY_0=safe.directory','-e','GIT_CONFIG_VALUE_0=/work',
    '-e','GIT_CONFIG_KEY_1=safe.directory','-e','GIT_CONFIG_VALUE_1=/ide',
    '-e','PYTHONPATH=/tmp/browserdeps:/work/server/src:/work/src:/work/driver_plugin/src:/ide/src:/work/scripts',
    '-e','QT_QPA_PLATFORM=offscreen','-e','PYTHONDONTWRITEBYTECODE=1','--entrypoint','sh',$runner,'-ec')
$script='python -m pip install --disable-pip-version-check --no-index --no-deps --target /tmp/browserdeps /wheels/*.whl >/dev/null && python -m pytest -q -p no:cacheprovider "$@"'
& docker run @settings $script sh @($cases[$Suite]) "--junitxml=/receipts/$Suite.xml"
exit $LASTEXITCODE
