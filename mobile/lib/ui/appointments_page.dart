import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import 'widgets.dart';

class AppointmentsPage extends ConsumerStatefulWidget {
  const AppointmentsPage({super.key});

  @override
  ConsumerState<AppointmentsPage> createState() => _AppointmentsPageState();
}

class _AppointmentsPageState extends ConsumerState<AppointmentsPage> {
  late Future<List<Map<String, dynamic>>> _future;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<List<Map<String, dynamic>>> _load() async {
    final data = asMap(await ref.read(apiProvider).get('/appointments', query: {'page_size': 100}));
    return asListOfMaps(data['items']);
  }

  void _reload() => setState(() => _future = _load());

  Future<void> _run(Future<void> Function() action, String message) async {
    setState(() => _busy = true);
    try {
      await action();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
      _reload();
    } catch (error) {
      if (!mounted) return;
      final msg = error is ApiException ? error.message : '$error';
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = ref.watch(sessionProvider);
    final role = session.role;
    return PageFrame(
      title: context.tr('appointments'),
      subtitle: role == 'student'
          ? context.tr('apptSubtitleStudent')
          : role == 'consultant'
              ? context.tr('apptSubtitleConsultant')
              : role == 'parent'
                  ? context.tr('apptSubtitleParent')
                  : context.tr('apptSubtitleAdmin'),
      action: role == 'student'
          ? FilledButton.icon(
              onPressed: _busy ? null : _book,
              icon: const Icon(Icons.add_rounded),
              label: Text(context.tr('bookSession')),
            )
          : IconButton.filledTonal(onPressed: _reload, icon: const Icon(Icons.refresh_rounded)),
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) return const LoadingView();
          if (snapshot.hasError) {
            return ErrorView(message: '${snapshot.error}', onRetry: _reload);
          }
          final items = snapshot.data ?? const [];
          if (items.isEmpty) {
            return EmptyState(
              title: context.tr('noAppointments'),
              body: role == 'student' ? context.tr('emptyApptStudent') : null,
              icon: Icons.event_busy_outlined,
              action: role == 'student'
                  ? FilledButton.tonal(onPressed: _book, child: Text(context.tr('bookSession')))
                  : null,
            );
          }
          return Column(
            children: [
              for (final appointment in items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: _AppointmentCard(
                    appointment: appointment,
                    role: role,
                    busy: _busy,
                    onConfirm: () => _updateStatus(appointment, 'confirmed'),
                    onComplete: () => _updateStatus(appointment, 'completed'),
                    onNoShow: () => _updateStatus(appointment, 'no_show'),
                    onCancel: () => _cancel(appointment),
                    onChange: () => _requestChange(appointment),
                    onApprove: (id) => _decideChange(id, true),
                    onReject: (id) => _decideChange(id, false),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }

  Future<void> _book() async {
    final slots = await showDialog<List<Map<String, dynamic>>>(
      context: context,
      builder: (_) => const _BookDialog(),
    );
    if (slots == null || slots.isEmpty || !mounted) return;
    final selected = slots.first;
    final reasonController = TextEditingController();
    final reason = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('bookSession')),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Builder(builder: (context) {
              final localStart = selected['local_start']?.toString();
              final dt = DateTime.tryParse(localStart ?? selected['starts_at']?.toString() ?? '');
              final label = dt == null
                  ? '${formatDate(selected['starts_at']?.toString())} · ${formatTime(selected['starts_at']?.toString())}'
                  : '${DateFormat('EEE, MMM d').format(dt)} · ${DateFormat('HH:mm').format(dt)}';
              return Text(label);
            }),
            const SizedBox(height: 16),
            TextField(
              controller: reasonController,
              maxLines: 3,
              decoration: InputDecoration(labelText: context.tr('reason'), hintText: context.tr('focusHint')),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(context.tr('cancel'))),
          FilledButton(
            onPressed: () => Navigator.pop(context, reasonController.text.trim()),
            child: Text(context.tr('confirm')),
          ),
        ],
      ),
    );
    if (reason == null || !mounted) return;
    final message = context.tr('booked');
    await _run(() async {
      await ref.read(apiProvider).post('/appointments/book', data: {
        'starts_at': selected['starts_at'],
        if (reason.isNotEmpty) 'reason': reason,
      });
    }, message);
  }

  Future<void> _updateStatus(Map<String, dynamic> appointment, String status) async {
    await _run(() async {
      await ref.read(apiProvider).patch('/appointments/${appointment['id']}/status', data: {'status': status});
    }, context.tr('appointmentUpdated'));
  }

  Future<void> _cancel(Map<String, dynamic> appointment) async {
    final controller = TextEditingController();
    final reason = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('cancel')),
        content: TextField(
          controller: controller,
          maxLines: 2,
          decoration: InputDecoration(labelText: context.tr('reason')),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(context.tr('keep'))),
          FilledButton(onPressed: () => Navigator.pop(context, controller.text.trim()), child: Text(context.tr('confirm'))),
        ],
      ),
    );
    if (reason == null || !mounted) return;
    final message = context.tr('appointmentCancelled');
    await _run(() async {
      await ref.read(apiProvider).post('/appointments/${appointment['id']}/cancel', data: {
        if (reason.isNotEmpty) 'reason': reason,
      });
    }, message);
  }

  Future<void> _requestChange(Map<String, dynamic> appointment) async {
    final data = asMap(await ref.read(apiProvider).get(
      '/appointments/${appointment['id']}/change-options',
      query: {'days': 21},
    ));
    final options = asListOfMaps(data['options']);
    if (!mounted) return;
    if (options.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(context.tr('noAlternativeSlots'))));
      return;
    }
    final choice = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('chooseNewTime')),
        content: SizedBox(
          width: 430,
          height: 380,
          child: ListView.separated(
            itemCount: options.length,
            separatorBuilder: (_, _) => const Divider(height: 1),
            itemBuilder: (context, index) {
              final option = options[index];
              return ListTile(
                leading: const Icon(Icons.schedule_rounded),
                title: Text('${formatDate(option['starts_at']?.toString())} · ${formatTime(option['starts_at']?.toString())}'),
                subtitle: Text('${option['duration_minutes']} ${context.tr('minutesUnit')} · ${option['timezone']}'),
                onTap: () => Navigator.pop(context, option),
              );
            },
          ),
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(context), child: Text(context.tr('cancel')))],
      ),
    );
    if (choice == null || !mounted) return;
    final message = context.tr('changeRequestSent');
    await _run(() async {
      await ref.read(apiProvider).post('/appointments/${appointment['id']}/change-request', data: {
        'preferred_starts_at': choice['starts_at'],
      });
    }, message);
  }

  Future<void> _decideChange(String changeId, bool approve) async {
    await _run(() async {
      await ref.read(apiProvider).post('/appointment-changes/$changeId/${approve ? 'approve' : 'reject'}', data: {});
    }, approve ? context.tr('changeApproved') : context.tr('changeRejected'));
  }
}

class _AppointmentCard extends StatelessWidget {
  const _AppointmentCard({
    required this.appointment,
    required this.role,
    required this.busy,
    required this.onConfirm,
    required this.onComplete,
    required this.onNoShow,
    required this.onCancel,
    required this.onChange,
    required this.onApprove,
    required this.onReject,
  });

  final Map<String, dynamic> appointment;
  final String role;
  final bool busy;
  final VoidCallback onConfirm;
  final VoidCallback onComplete;
  final VoidCallback onNoShow;
  final VoidCallback onCancel;
  final VoidCallback onChange;
  final ValueChanged<String> onApprove;
  final ValueChanged<String> onReject;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final consultant = asMap(appointment['consultant']);
    final student = asMap(appointment['student']);
    final counterpart = role == 'consultant' ? student : consultant;
    final pending = appointment['pending_change_request'] == null
        ? null
        : asMap(appointment['pending_change_request']);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 56,
                  height: 56,
                  decoration: BoxDecoration(
                    color: scheme.primaryContainer,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Text(
                        DateFormat('MMM').format(DateTime.parse(appointment['starts_at'].toString()).toLocal()).toUpperCase(),
                        style: TextStyle(fontSize: 9, fontWeight: FontWeight.w800, color: scheme.onPrimaryContainer),
                      ),
                      Text(
                        DateFormat('d').format(DateTime.parse(appointment['starts_at'].toString()).toLocal()),
                        style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: scheme.onPrimaryContainer),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              counterpart['full_name']?.toString() ?? context.tr('sessionFallback'),
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                          ),
                          StatusChip(appointment['status']?.toString()),
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${formatDate(appointment['starts_at']?.toString())} · ${formatTime(appointment['starts_at']?.toString())} – ${formatTime(appointment['ends_at']?.toString())}',
                        style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 13),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${asInt(appointment['duration_minutes'])} ${context.tr('minutesUnit')} · ${appointment['source'] ?? 'scheduled'}',
                        style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 12),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            if ((appointment['reason'] ?? '').toString().isNotEmpty) ...[
              const SizedBox(height: 12),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: scheme.surfaceContainerLow,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text('${context.tr('reasonPrefix')} ${appointment['reason']}', style: const TextStyle(fontSize: 12)),
              ),
            ],
            if ((appointment['consultant_notes'] ?? '').toString().isNotEmpty) ...[
              const SizedBox(height: 8),
              Text('${context.tr('consultantPrefix')} ${appointment['consultant_notes']}', style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant)),
            ],
            if (pending != null) ...[
              const SizedBox(height: 12),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFB26A2C).withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      context.trp('changeRequested', {
                        'time': formatDateTime(pending['preferred_starts_at']?.toString()),
                      }),
                      style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12),
                    ),
                    if ((pending['student_note'] ?? '').toString().isNotEmpty)
                      Text(pending['student_note'].toString(), style: const TextStyle(fontSize: 12)),
                    if (role == 'consultant' || role == 'admin') ...[
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          FilledButton.tonal(
                            onPressed: busy ? null : () => onApprove(pending['id'].toString()),
                            child: Text(context.tr('approve')),
                          ),
                          const SizedBox(width: 8),
                          OutlinedButton(
                            onPressed: busy ? null : () => onReject(pending['id'].toString()),
                            child: Text(context.tr('reject')),
                          ),
                        ],
                      ),
                    ],
                  ],
                ),
              ),
            ],
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                if (role == 'consultant' || role == 'admin') ...[
                  if (appointment['status'] == 'pending')
                    FilledButton.icon(onPressed: busy ? null : onConfirm, icon: const Icon(Icons.check, size: 18), label: Text(context.tr('confirm'))),
                  if (appointment['status'] == 'confirmed')
                    FilledButton.tonalIcon(onPressed: busy ? null : onComplete, icon: const Icon(Icons.done_all, size: 18), label: Text(context.tr('complete'))),
                  if (appointment['status'] == 'confirmed')
                    OutlinedButton(onPressed: busy ? null : onNoShow, child: Text(context.tr('noShow'))),
                ],
                if (role == 'student' && appointment['can_request_change'] == true && pending == null)
                  OutlinedButton.icon(onPressed: busy ? null : onChange, icon: const Icon(Icons.swap_horiz, size: 18), label: Text(context.tr('requestChange'))),
                if (appointment['can_cancel'] == true && appointment['status'] != 'cancelled')
                  TextButton(onPressed: busy ? null : onCancel, child: Text(context.tr('cancel'))),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _BookDialog extends ConsumerStatefulWidget {
  const _BookDialog();

  @override
  ConsumerState<_BookDialog> createState() => _BookDialogState();
}

class _BookDialogState extends ConsumerState<_BookDialog> {
  late Future<List<Map<String, dynamic>>> _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  String _ymd(DateTime d) =>
      '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

  Future<List<Map<String, dynamic>>> _load() async {
    final now = DateTime.now();
    final today = _ymd(now);
    final until = _ymd(now.add(const Duration(days: 14)));
    final data = asMap(await ref.read(apiProvider).get('/availability/slots', query: {
      'from_date': today,
      'to_date': until,
    }));
    return asListOfMaps(data['slots']);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(context.tr('bookSession')),
      content: SizedBox(
        width: 440,
        height: 430,
        child: FutureBuilder<List<Map<String, dynamic>>>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) return const LoadingView();
            if (snapshot.hasError) return ErrorView(message: '${snapshot.error}');
            final slots = snapshot.data ?? const [];
            if (slots.isEmpty) {
              return EmptyState(
                title: context.tr('openSlots'),
                body: context.tr('openSlotsBody'),
                icon: Icons.event_busy_outlined,
                action: TextButton(onPressed: () => setState(() => _future = _load()), child: Text(context.tr('retry'))),
              );
            }
            return ListView.separated(
              itemCount: slots.length,
              separatorBuilder: (_, _) => const Divider(height: 1),
              itemBuilder: (context, index) {
                final slot = slots[index];
                final localStart = slot['local_start']?.toString();
                final dt = DateTime.tryParse(localStart ?? slot['starts_at']?.toString() ?? '');
                final dateLabel = dt == null
                    ? formatDate(slot['starts_at']?.toString())
                    : DateFormat('EEE, MMM d').format(dt);
                final timeLabel = dt == null
                    ? formatTime(slot['starts_at']?.toString())
                    : DateFormat('HH:mm').format(dt);
                return ListTile(
                  leading: const Icon(Icons.schedule_rounded),
                  title: Text('$dateLabel · $timeLabel'),
                  subtitle: Text('${slot['duration_minutes']} ${context.tr('minutesUnit')} · ${slot['timezone'] ?? ''}'),
                  onTap: () => Navigator.pop(context, [slot]),
                );
              },
            );
          },
        ),
      ),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: Text(context.tr('cancel')))],
    );
  }
}
