import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';

/// Lets the user point the app at a Wi-Fi address, the USB tunnel, or any
/// other backend (including a public tunnel) without rebuilding the APK.
class ServerSettingsPanel extends ConsumerStatefulWidget {
  const ServerSettingsPanel({super.key, this.compact = false, this.onSaved});

  final bool compact;
  final VoidCallback? onSaved;

  @override
  ConsumerState<ServerSettingsPanel> createState() =>
      _ServerSettingsPanelState();
}

class _ServerSettingsPanelState extends ConsumerState<ServerSettingsPanel> {
  late final TextEditingController _controller = TextEditingController(
    text: ApiClient.apiBaseUrl,
  );
  bool _testing = false;
  bool _saving = false;
  Duration? _latency;
  bool _failed = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _use(String url) {
    setState(() {
      _controller.text = url;
      _latency = null;
      _failed = false;
    });
  }

  Future<void> _test() async {
    FocusScope.of(context).unfocus();
    setState(() {
      _testing = true;
      _latency = null;
      _failed = false;
    });
    final latency = await ApiConfig.probe(_controller.text);
    if (!mounted) return;
    setState(() {
      _testing = false;
      _latency = latency;
      _failed = latency == null;
    });
  }

  Future<void> _save() async {
    FocusScope.of(context).unfocus();
    setState(() => _saving = true);
    try {
      final changed = await ref
          .read(sessionProvider.notifier)
          .switchServer(_controller.text);
      if (!mounted) return;
      final messenger = ScaffoldMessenger.maybeOf(context);
      messenger?.showSnackBar(
        SnackBar(content: Text(context.tr('serverSaved'))),
      );
      if (!changed) widget.onSaved?.call();
      // A changed address clears the session; the router returns to /login.
      if (changed && !ref.read(sessionProvider).authenticated) {
        widget.onSaved?.call();
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final spacing = widget.compact ? 10.0 : 14.0;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        TextField(
          controller: _controller,
          keyboardType: TextInputType.url,
          textInputAction: TextInputAction.done,
          autocorrect: false,
          onChanged: (_) => setState(() {
            _latency = null;
            _failed = false;
          }),
          decoration: InputDecoration(
            labelText: context.tr('serverAddress'),
            hintText: 'http://192.168.1.103:8000/api/v1',
            prefixIcon: const Icon(Icons.dns_outlined),
            helperText: widget.compact ? null : context.tr('serverAddressHint'),
          ),
        ),
        SizedBox(height: spacing),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            ActionChip(
              avatar: const Icon(Icons.wifi_rounded, size: 16),
              label: Text(context.tr('useWifi')),
              onPressed: () => _use(ApiConfig.lanBaseUrl),
            ),
            ActionChip(
              avatar: const Icon(Icons.usb_rounded, size: 16),
              label: Text(context.tr('useUsb')),
              onPressed: () => _use(ApiConfig.usbBaseUrl),
            ),
          ],
        ),
        SizedBox(height: spacing),
        Row(
          children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _testing || _saving ? null : _test,
                icon: _testing
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.speed_rounded),
                label: Text(context.tr('testConnection')),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: FilledButton.icon(
                onPressed: _saving ? null : _save,
                icon: _saving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.save_outlined),
                label: Text(context.tr('saveServer')),
              ),
            ),
          ],
        ),
        if (_latency != null || _failed) ...[
          SizedBox(height: spacing),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: (_failed ? scheme.error : scheme.primary).withValues(
                alpha: 0.10,
              ),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Row(
              children: [
                Icon(
                  _failed ? Icons.cloud_off_rounded : Icons.cloud_done_rounded,
                  size: 18,
                  color: _failed ? scheme.error : scheme.primary,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    _failed
                        ? context.tr('serverUnreachable')
                        : context.trp('serverReachable', {
                            'ms': '${_latency!.inMilliseconds}',
                          }),
                    style: TextStyle(
                      fontSize: 12,
                      color: _failed ? scheme.error : scheme.primary,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
        if (widget.compact) ...[
          SizedBox(height: spacing),
          Text(
            context.tr('serverAddressHint'),
            style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant),
          ),
        ],
      ],
    );
  }
}

Future<void> showServerSettingsDialog(BuildContext context) {
  return showDialog<void>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: Text(dialogContext.tr('serverSettings')),
      content: SizedBox(
        width: 460,
        child: SingleChildScrollView(
          child: ServerSettingsPanel(
            compact: true,
            onSaved: () => Navigator.of(dialogContext).pop(),
          ),
        ),
      ),
    ),
  );
}
