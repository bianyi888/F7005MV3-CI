'use strict';
'require view';
'require rpc';
'require ui';
'require poll';

var getStatus = rpc.declare({ object: 'momo.zxsec', method: 'status', expect: {} });
var start = rpc.declare({ object: 'momo.zxsec', method: 'start', params: ['action', 'version'], expect: {} });

return view.extend({
    load: function() { return getStatus(); },
    render: function(data) {
        var current = E('span'), previous = E('span'), message = E('p');
        var log = E('pre', { style: 'white-space:pre-wrap;max-height:28em;overflow:auto' });
        var tag = E('input', { 'class': 'cbi-input-text', placeholder: 'latest', value: 'latest' });
        var modeLabels = { tx: 'TX 硬件加密 / RX 软件解密', '1': 'TX + RX 双向硬件加解密（默认）', '0': 'TX + RX 全软件加解密' };
        var activeMode = E('span');
        var modeChoice = E('select', { 'class': 'cbi-input-select' }, [
            E('option', { 'value': 'tx' }, modeLabels.tx),
            E('option', { 'value': '1' }, modeLabels['1']),
            E('option', { 'value': '0' }, modeLabels['0'])
        ]);
        var modeDirty = false, savedMode = '1';
        var update, rollback, applyMode, pending = false;
        function updateModeButton() {
            applyMode.disabled = modeChoice.disabled || modeChoice.value === savedMode;
        }
        modeChoice.addEventListener('change', function() {
            modeDirty = true;
            updateModeButton();
        });
        function refresh(state) {
            current.textContent = state.current || '无法读取';
            previous.textContent = state.previous || '暂无';
            message.textContent = state.message || '';
            log.textContent = state.log || '暂无操作日志。';
            savedMode = Object.prototype.hasOwnProperty.call(modeLabels, state.mode) ? state.mode : '1';
            activeMode.textContent = modeLabels[savedMode];
            if (!modeDirty) modeChoice.value = savedMode;
            if (modeChoice.value === savedMode) modeDirty = false;
            update.disabled = rollback.disabled = modeChoice.disabled = pending || !!state.busy || !L.hasViewPermission();
            if (!state.previous) rollback.disabled = true;
            tag.disabled = pending || !!state.busy;
            updateModeButton();
        }
        function perform(action) {
            var version = action === 'mode' ? modeChoice.value : (tag.value.trim() || 'latest');
            if (action === 'mode' && !Object.prototype.hasOwnProperty.call(modeLabels, version)) return;
            if (action === 'update' && version !== 'latest' && !/^hy2-zxsec-exp[1-9][0-9]*$/.test(version)) {
                ui.addNotification(null, E('p', '请输入 latest 或完整发布标签，例如 hy2-zxsec-exp2。'), 'error');
                return;
            }
            ui.showModal(action === 'mode' ? '切换 QUIC 加速模式' : (action === 'rollback' ? '回退内核' : '更新ZXSEC sing-box 内核'), [
                E('p', action === 'mode' ? '切换为：' + modeLabels[version] + '。如果 Momo 正在运行，将短暂中断代理连接并重启服务；启动检查失败时尝试恢复原模式。' : '操作会短暂中断代理连接。新内核将先检查当前 momo 配置，启动检查失败时会尝试恢复原内核。'),
                E('div', { 'class': 'right' }, [
                    E('button', { 'class': 'btn', click: ui.hideModal }, '取消'),
                    ' ',
                    E('button', { 'class': 'btn cbi-button-action', click: function() {
                        ui.hideModal();
                        pending = true;
                        update.disabled = rollback.disabled = applyMode.disabled = modeChoice.disabled = true;
                        start(action, action === 'rollback' ? 'latest' : version).then(function(result) {
                            if (!result.accepted) throw new Error(result.message || '操作未接受');
                            if (action === 'mode') modeDirty = false;
                            message.textContent = '操作已开始，正在获取进度……';
                        }).catch(function(err) {
                            ui.addNotification(null, E('p', String(err)), 'error');
                        }).finally(function() {
                            pending = false;
                            getStatus().then(refresh).catch(function() {});
                        });
                    } }, '确认')
                ])
            ]);
        }
        update = E('button', { 'class': 'btn cbi-button-action', click: function() { perform('update'); } }, '更新ZXSEC sing-box 内核');
        rollback = E('button', { 'class': 'btn', click: function() { perform('rollback'); } }, '回退上一版');
        applyMode = E('button', { 'class': 'btn cbi-button-action', click: function() { perform('mode'); } }, '应用加速模式');
        refresh(data);
        poll.add(function() { return getStatus().then(refresh); }, 3);
        return E('div', {}, [
            E('h2', 'momo · ZXSEC sing-box 内核管理'),
            E('p', '仅使用 bianyi888/F7005MV3-CI 的 ZXSEC ARM64 实验内核（exp2 及以后），校验 SHA-256 后安装。请先确保 momo 正常运行。'),
            E('h3', 'QUIC / HY2 加速模式'),
            E('p', {}, ['当前保存模式：', activeMode]),
            E('div', {}, [modeChoice, ' ', applyMode]),
            E('p', '仅影响 QUIC AES-GCM 数据加解密；ChaCha20 或硬件不可用时使用软件回退，不改变 NPU 转发设置。'),
            E('h3', '内核升级'),
            E('p', {}, ['当前内核：', current]),
            E('p', {}, ['可回退内核：', previous]),
            E('p', {}, ['目标版本：', tag]),
            E('p', 'latest 表示此专用渠道的最新实验内核；也可填写完整版本标签。更新重启后保留，重刷固件后以新固件预装版本为准。'),
            E('div', {}, [update, ' ', rollback]),
            message,
            E('h3', '操作日志'), log
        ]);
    },
    handleSave: null,
    handleSaveApply: null,
    handleReset: null
});
