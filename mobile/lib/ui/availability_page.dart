import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import 'widgets.dart';

// Python weekday convention used by the backend: Monday = 0 … Sunday = 6.
// The map is ordered for the Persian week: Saturday first, Friday last.
const _weekdays = <int, String>{
  5: 'saturday',
  6: 'sunday',
  0: 'monday',
  1: 'tuesday',
  2: 'wednesday',
  3: 'thursday',
  4: 'friday',
};

class AvailabilityPage extends ConsumerStatefulWidget {
  const AvailabilityPage({super.key});

  @override
  ConsumerState<AvailabilityPage> createState() => _AvailabilityPageState();
}

class _AvailabilityPageState extends ConsumerState<AvailabilityPage> {
  late Future<_AvailabilityData> _future;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<_AvailabilityData> _load() async {
    final api = ref.read(apiProvider);
    final windows = asListOfMaps(await api.get('/availability'));
    final blocks = asListOfMaps(await api.get('/availability/blocked'));
    return _AvailabilityData(windows: windows, blocks: blocks);
  }

  void _reload() => setState(() => _future = _load());

  Future<void> _addWindow({int? copyFromWeekday}) async {
    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => _WindowDialog(initialWeekday: copyFromWeekday),
    );
    if (result == null || !mounted) return;
    final start = result['start_time']?.toString() ?? '';
    final end = result['end_time']?.toString() ?? '';
    final duration = asInt(result['appointment_duration_minutes']);
    final interval = asInt(result['interval_minutes']);
    if (start.compareTo(end) >= 0) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(context.tr('invalidTimeRange'))));
      return;
    }
    if (duration < 1 || interval < 1) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(context.tr('invalidMinutes'))));
      return;
    }
    setState(() => _busy = true);
    try {
      await ref
          .read(apiProvider)
          .post(
            '/availability',
            data: {
              'windows': [result],
            },
          );
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(context.tr('availabilitySaved'))));
      _reload();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _copyDay(int sourceWeekday) async {
    final target = await showDialog<int>(
      context: context,
      builder: (ctx) => SimpleDialog(
        title: Text(ctx.tr('copyDay')),
        children: [
          for (final entry in _weekdays.entries)
            if (entry.key != sourceWeekday)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(ctx, entry.key),
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 6),
                  child: Text(ctx.tr(entry.value)),
                ),
              ),
        ],
      ),
    );
    if (target == null || !mounted) return;
    final data = await _future;
    final sourceWindows = data.windows
        .where((w) => asInt(w['weekday']) == sourceWeekday)
        .toList();
    if (sourceWindows.isEmpty) return;
    setState(() => _busy = true);
    try {
      final api = ref.read(apiProvider);
      final payload = [
        for (final w in sourceWindows)
          {
            'weekday': target,
            'start_time': _hm(w['start_time']),
            'end_time': _hm(w['end_time']),
            'appointment_duration_minutes': asInt(
              w['appointment_duration_minutes'],
              20,
            ),
            'interval_minutes': asInt(w['interval_minutes'], 20),
            'timezone': w['timezone'] ?? 'Asia/Tehran',
          },
      ];
      await api.post('/availability', data: {'windows': payload});
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(context.tr('availabilitySaved'))));
      _reload();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _toggleWindow(Map<String, dynamic> window, bool active) async {
    setState(() => _busy = true);
    try {
      await ref
          .read(apiProvider)
          .patch('/availability/${window['id']}', data: {'is_active': active});
      _reload();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _deleteWindow(Map<String, dynamic> window) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(ctx.tr('delete')),
        content: Text(ctx.tr('confirmAction')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: Text(ctx.tr('cancel')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(ctx.tr('delete')),
          ),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _busy = true);
    try {
      await ref.read(apiProvider).delete('/availability/${window['id']}');
      _reload();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _previewSlots() async {
    final now = DateTime.now();
    final from = DateTime(now.year, now.month, now.day);
    final to = from.add(const Duration(days: 7));
    try {
      final res = asMap(
        await ref
            .read(apiProvider)
            .get(
              '/availability/slots',
              query: {'from_date': _ymd(from), 'to_date': _ymd(to)},
            ),
      );
      final slots = asListOfMaps(res['slots']);
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(ctx.tr('slotPreview')),
          content: SizedBox(
            width: 420,
            child: slots.isEmpty
                ? Text(ctx.tr('noAvailableSlots'))
                : SingleChildScrollView(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        for (final slot in slots.take(40))
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 4),
                            child: Text(
                              '• ${formatDateTime(slot['starts_at']?.toString())} - ${formatTime(slot['ends_at']?.toString())}',
                            ),
                          ),
                        if (slots.length > 40)
                          Padding(
                            padding: const EdgeInsets.only(top: 8),
                            child: Text(
                              '... +${slots.length - 40}',
                              style: TextStyle(
                                color: Theme.of(
                                  ctx,
                                ).colorScheme.onSurfaceVariant,
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: Text(ctx.tr('close')),
            ),
          ],
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    }
  }

  Future<void> _addBlock() async {
    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => const _BlockDialog(),
    );
    if (result == null || !mounted) return;
    final starts = DateTime.tryParse(result['starts_at']?.toString() ?? '');
    final ends = DateTime.tryParse(result['ends_at']?.toString() ?? '');
    if (starts == null || ends == null || !ends.isAfter(starts)) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(context.tr('invalidTimeRange'))));
      return;
    }
    setState(() => _busy = true);
    try {
      await ref.read(apiProvider).post('/availability/blocked', data: result);
      _reload();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _deleteBlock(Map<String, dynamic> block) async {
    setState(() => _busy = true);
    try {
      await ref
          .read(apiProvider)
          .delete('/availability/blocked/${block['id']}');
      _reload();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = ref.watch(sessionProvider);
    if (session.role != 'consultant' && session.role != 'admin') {
      return EmptyState(
        title: context.tr('consultantAccessRequired'),
        icon: Icons.lock_outline,
      );
    }
    final scheme = Theme.of(context).colorScheme;

    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          LayoutBuilder(
            builder: (context, constraints) {
              final compact = constraints.maxWidth < 620;
              final heading = Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    context.tr('availability'),
                    style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    context.tr('manageAvailability'),
                    style: TextStyle(color: scheme.onSurfaceVariant),
                  ),
                ],
              );
              final actions = Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  OutlinedButton.icon(
                    onPressed: _busy ? null : _previewSlots,
                    icon: const Icon(Icons.visibility_outlined),
                    label: Text(context.tr('previewSlots')),
                  ),
                  FilledButton.icon(
                    onPressed: _busy ? null : () => _addWindow(),
                    icon: const Icon(Icons.add),
                    label: Text(context.tr('addWindow')),
                  ),
                ],
              );
              if (compact) {
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [heading, const SizedBox(height: 12), actions],
                );
              }
              return Row(
                children: [
                  Expanded(child: heading),
                  const SizedBox(width: 12),
                  actions,
                ],
              );
            },
          ),
          const SizedBox(height: 8),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Text(
                context.tr('availabilityRule'),
                style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 13),
              ),
            ),
          ),
          const SizedBox(height: 16),
          FutureBuilder<_AvailabilityData>(
            future: _future,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) {
                return const LoadingView();
              }
              if (snapshot.hasError) {
                return ErrorView(
                  message: '${snapshot.error}',
                  onRetry: _reload,
                );
              }
              final data = snapshot.data;
              if (data == null) return const SizedBox.shrink();
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (final entry in _weekdays.entries) ...[
                    _DaySection(
                      weekday: entry.key,
                      label: context.tr(entry.value),
                      windows: data.windows
                          .where((w) => asInt(w['weekday']) == entry.key)
                          .toList(),
                      busy: _busy,
                      onAdd: () => _addWindow(copyFromWeekday: entry.key),
                      onCopy: () => _copyDay(entry.key),
                      onToggle: _toggleWindow,
                      onDelete: _deleteWindow,
                    ),
                    const SizedBox(height: 12),
                  ],
                  const SizedBox(height: 8),
                  SectionHeader(
                    context.tr('blockedPeriods'),
                    trailing: TextButton.icon(
                      onPressed: _busy ? null : _addBlock,
                      icon: const Icon(Icons.block),
                      label: Text(context.tr('blockDate')),
                    ),
                  ),
                  if (data.blocks.isEmpty)
                    EmptyState(
                      title: context.tr('noData'),
                      icon: Icons.event_busy_outlined,
                    )
                  else
                    for (final block in data.blocks)
                      Card(
                        margin: const EdgeInsets.only(bottom: 10),
                        child: ListTile(
                          leading: const Icon(Icons.block_rounded),
                          title: Text(
                            '${formatDateTime(block['starts_at']?.toString())} → ${formatDateTime(block['ends_at']?.toString())}',
                          ),
                          subtitle: Text((block['reason'] ?? '').toString()),
                          trailing: IconButton(
                            icon: const Icon(Icons.delete_outline),
                            onPressed: _busy ? null : () => _deleteBlock(block),
                          ),
                        ),
                      ),
                ],
              );
            },
          ),
        ],
      ),
    );
  }
}

class _AvailabilityData {
  const _AvailabilityData({required this.windows, required this.blocks});
  final List<Map<String, dynamic>> windows;
  final List<Map<String, dynamic>> blocks;
}

class _DaySection extends StatelessWidget {
  const _DaySection({
    required this.weekday,
    required this.label,
    required this.windows,
    required this.busy,
    required this.onAdd,
    required this.onCopy,
    required this.onToggle,
    required this.onDelete,
  });
  final int weekday;
  final String label;
  final List<Map<String, dynamic>> windows;
  final bool busy;
  final VoidCallback onAdd;
  final VoidCallback onCopy;
  final void Function(Map<String, dynamic>, bool) onToggle;
  final void Function(Map<String, dynamic>) onDelete;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final active = windows.any((w) => w['is_active'] == true);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    label,
                    style: const TextStyle(
                      fontWeight: FontWeight.w800,
                      fontSize: 16,
                    ),
                  ),
                ),
                StatusChip(active ? 'available' : 'unavailable'),
                const SizedBox(width: 8),
                IconButton(
                  tooltip: context.tr('copyDay'),
                  onPressed: busy ? null : onCopy,
                  icon: const Icon(Icons.copy_all_outlined),
                ),
                IconButton(
                  tooltip: context.tr('addWindow'),
                  onPressed: busy ? null : onAdd,
                  icon: const Icon(Icons.add_circle_outline),
                ),
              ],
            ),
            if (windows.isEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  context.tr('unavailableDay'),
                  style: TextStyle(color: scheme.onSurfaceVariant),
                ),
              )
            else
              for (final w in windows)
                Container(
                  margin: const EdgeInsets.only(top: 8),
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: scheme.surfaceContainerLow,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Wrap(
                          spacing: 12,
                          runSpacing: 4,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Text(
                              '${_hm(w['start_time'])} – ${_hm(w['end_time'])}',
                              style: const TextStyle(
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            Text(
                              context.trp('sessionInterval', {
                                'duration':
                                    '${asInt(w['appointment_duration_minutes'])}',
                                'interval': '${asInt(w['interval_minutes'])}',
                              }),
                              style: TextStyle(
                                color: scheme.onSurfaceVariant,
                                fontSize: 12,
                              ),
                            ),
                          ],
                        ),
                      ),
                      Switch(
                        value: w['is_active'] == true,
                        onChanged: busy ? null : (v) => onToggle(w, v),
                      ),
                      IconButton(
                        onPressed: busy ? null : () => onDelete(w),
                        icon: const Icon(Icons.delete_outline),
                      ),
                    ],
                  ),
                ),
          ],
        ),
      ),
    );
  }
}

class _WindowDialog extends StatefulWidget {
  const _WindowDialog({this.initialWeekday});
  final int? initialWeekday;
  @override
  State<_WindowDialog> createState() => _WindowDialogState();
}

class _WindowDialogState extends State<_WindowDialog> {
  late int _weekday = widget.initialWeekday ?? 5;
  TimeOfDay _start = const TimeOfDay(hour: 9, minute: 0);
  TimeOfDay _end = const TimeOfDay(hour: 12, minute: 0);
  final _duration = TextEditingController(text: '20');
  final _interval = TextEditingController(text: '20');
  final _timezone = TextEditingController(text: 'Asia/Tehran');

  @override
  void dispose() {
    _duration.dispose();
    _interval.dispose();
    _timezone.dispose();
    super.dispose();
  }

  Future<void> _pickStart() async {
    final picked = await showTimePicker(context: context, initialTime: _start);
    if (picked != null) setState(() => _start = picked);
  }

  Future<void> _pickEnd() async {
    final picked = await showTimePicker(context: context, initialTime: _end);
    if (picked != null) setState(() => _end = picked);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(context.tr('addWindow')),
      content: SizedBox(
        width: 420,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<int>(
                initialValue: _weekday,
                decoration: InputDecoration(labelText: context.tr('day')),
                items: [
                  for (final e in _weekdays.entries)
                    DropdownMenuItem(
                      value: e.key,
                      child: Text(context.tr(e.value)),
                    ),
                ],
                onChanged: (v) => setState(() => _weekday = v ?? 5),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton(
                      onPressed: _pickStart,
                      child: Text(
                        '${context.tr('startTime')}: ${_start.format(context)}',
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: OutlinedButton(
                      onPressed: _pickEnd,
                      child: Text(
                        '${context.tr('endTime')}: ${_end.format(context)}',
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              TextField(
                controller: _duration,
                keyboardType: TextInputType.number,
                decoration: InputDecoration(
                  labelText: context.tr('durationMinutes'),
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: _interval,
                keyboardType: TextInputType.number,
                decoration: InputDecoration(
                  labelText: context.tr('intervalMinutes'),
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: _timezone,
                decoration: InputDecoration(
                  labelText: context.tr('timezoneIana'),
                ),
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text(context.tr('cancel')),
        ),
        FilledButton(
          onPressed: () {
            Navigator.pop(context, {
              'weekday': _weekday,
              'start_time': _fmtTime(_start),
              'end_time': _fmtTime(_end),
              'appointment_duration_minutes':
                  int.tryParse(_duration.text.trim()) ?? 20,
              'interval_minutes': int.tryParse(_interval.text.trim()) ?? 20,
              'timezone': _timezone.text.trim().isEmpty
                  ? 'Asia/Tehran'
                  : _timezone.text.trim(),
            });
          },
          child: Text(context.tr('save')),
        ),
      ],
    );
  }
}

class _BlockDialog extends StatefulWidget {
  const _BlockDialog();
  @override
  State<_BlockDialog> createState() => _BlockDialogState();
}

class _BlockDialogState extends State<_BlockDialog> {
  DateTime _start = DateTime.now().add(const Duration(hours: 1));
  DateTime _end = DateTime.now().add(const Duration(hours: 2));
  final _reason = TextEditingController();

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _pick(bool isStart) async {
    final initial = isStart ? _start : _end;
    final date = await showDatePicker(
      context: context,
      firstDate: DateTime.now().subtract(const Duration(days: 1)),
      lastDate: DateTime.now().add(const Duration(days: 365)),
      initialDate: initial,
    );
    if (date == null || !mounted) return;
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(initial),
    );
    if (time == null) return;
    setState(() {
      final v = DateTime(
        date.year,
        date.month,
        date.day,
        time.hour,
        time.minute,
      );
      if (isStart) {
        _start = v;
        if (!_end.isAfter(_start)) _end = _start.add(const Duration(hours: 1));
      } else {
        _end = v;
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(context.tr('blockDate')),
      content: SizedBox(
        width: 420,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            OutlinedButton(
              onPressed: () => _pick(true),
              child: Text(
                '${context.tr('fromLabel')}: ${formatDateTime(_start.toIso8601String())}',
              ),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: () => _pick(false),
              child: Text(
                '${context.tr('toLabel')}: ${formatDateTime(_end.toIso8601String())}',
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _reason,
              decoration: InputDecoration(labelText: context.tr('reason')),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text(context.tr('cancel')),
        ),
        FilledButton(
          onPressed: () {
            Navigator.pop(context, {
              'starts_at': _start.toUtc().toIso8601String(),
              'ends_at': _end.toUtc().toIso8601String(),
              'reason': _reason.text.trim(),
            });
          },
          child: Text(context.tr('save')),
        ),
      ],
    );
  }
}

String _hm(Object? value) {
  final raw = (value ?? '').toString();
  return raw.length >= 5 ? raw.substring(0, 5) : raw;
}

String _fmtTime(TimeOfDay t) =>
    '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

String _ymd(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
