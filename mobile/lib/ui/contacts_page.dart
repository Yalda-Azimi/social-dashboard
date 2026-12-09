import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import 'widgets.dart';

class ContactsPage extends ConsumerStatefulWidget {
  const ContactsPage({super.key});

  @override
  ConsumerState<ContactsPage> createState() => _ContactsPageState();
}

class _ContactsPageState extends ConsumerState<ContactsPage> {
  late Future<List<Map<String, dynamic>>> _future;
  bool _busy = false;
  String _status = 'all';

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<List<Map<String, dynamic>>> _load() async {
    final query = <String, dynamic>{'page_size': 100};
    if (_status != 'all') query['status'] = _status;
    final data = asMap(await ref.read(apiProvider).get('/contact-requests', query: query));
    return asListOfMaps(data['items']);
  }

  void _reload() => setState(() => _future = _load());

  Future<void> _call(String? phone) async {
    final p = (phone ?? '').trim();
    if (p.isEmpty) return;
    final uri = Uri(scheme: 'tel', path: p);
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    } else if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(p)));
    }
  }

  Future<void> _advance(Map<String, dynamic> item, String status) async {
    String? outcome;
    if (status == 'contact_completed') {
      final controller = TextEditingController();
      outcome = await showDialog<String>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(context.tr('callOutcome')),
          content: TextField(
            controller: controller,
            maxLines: 4,
            decoration: InputDecoration(labelText: context.tr('whatWasAgreed')),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: Text(context.tr('cancel'))),
            FilledButton(onPressed: () => Navigator.pop(context, controller.text.trim()), child: Text(context.tr('complete'))),
          ],
        ),
      );
      if (outcome == null || outcome.isEmpty) return;
    }
    setState(() => _busy = true);
    try {
      await ref.read(apiProvider).patch('/contact-requests/${item['id']}', data: {
        'status': status,
        'outcome_notes': ?outcome,
      });
      _reload();
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final role = ref.watch(sessionProvider).role;
    if (role == 'student') {
      return PageFrame(
        title: context.tr('contacts'),
        subtitle: context.tr('studentContactSubtitle'),
        child: EmptyState(
          title: context.tr('studentContactFeatureTitle'),
          body: context.tr('studentContactFeatureBody'),
          icon: Icons.support_agent_rounded,
        ),
      );
    }
    return PageFrame(
      title: context.tr('contacts'),
      subtitle: role == 'parent'
          ? context.tr('contactsSubtitleParent')
          : context.tr('contactsSubtitleStaff'),
      action: role == 'parent'
          ? FilledButton.icon(
              onPressed: _busy ? null : _create,
              icon: const Icon(Icons.add_comment_outlined),
              label: Text(context.tr('sendRequest')),
            )
          : IconButton.filledTonal(onPressed: _reload, icon: const Icon(Icons.refresh_rounded)),
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          final filter = (role == 'consultant' || role == 'admin')
              ? Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final value in ['all', 'new', 'acknowledged', 'in_progress', 'contact_completed', 'cancelled'])
                        ChoiceChip(
                          label: Text(_statusLabel(context, value)),
                          selected: _status == value,
                          onSelected: (_) => setState(() {
                            _status = value;
                            _reload();
                          }),
                        ),
                    ],
                  ),
                )
              : const SizedBox.shrink();
          if (snapshot.connectionState == ConnectionState.waiting) return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [filter, const LoadingView()]);
          if (snapshot.hasError) return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [filter, ErrorView(message: '${snapshot.error}', onRetry: _reload)]);
          final items = snapshot.data ?? const [];
          if (items.isEmpty) {
            return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [filter, EmptyState(
              title: context.tr('noContacts'),
              body: role == 'parent' ? context.tr('emptyContactParent') : null,
              icon: Icons.inbox_outlined,
              action: role == 'parent'
                  ? FilledButton.tonal(onPressed: _create, child: Text(context.tr('sendRequest')))
                  : null,
            )]);
          }
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              filter,
              for (final item in items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: _ContactCard(
                    item: item,
                    staff: role == 'consultant' || role == 'admin',
                    busy: _busy,
                    onAdvance: (status) => _advance(item, status),
                    onCall: _call,
                  ),
                ),
            ],
          );
        },
      ),
    );
  }

  Future<void> _create() async {
    final created = await showDialog<bool>(
      context: context,
      builder: (_) => const _ContactDialog(),
    );
    if (created == true && mounted) {
      _reload();
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(context.tr('requestSent'))));
    }
  }
}

class _ContactCard extends StatelessWidget {
  const _ContactCard({
    required this.item,
    required this.staff,
    required this.busy,
    required this.onAdvance,
    required this.onCall,
  });

  final Map<String, dynamic> item;
  final bool staff;
  final bool busy;
  final ValueChanged<String> onAdvance;
  final ValueChanged<String?> onCall;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final parent = asMap(item['parent']);
    final student = asMap(item['student']);
    final status = item['status']?.toString() ?? 'new';
    final next = switch (status) {
      'new' => 'acknowledged',
      'acknowledged' => 'in_progress',
      'in_progress' => 'contact_completed',
      _ => null,
    };
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                AvatarCircle(name: parent['full_name']?.toString()),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(parent['full_name']?.toString() ?? context.tr('roleParent'), style: Theme.of(context).textTheme.titleMedium),
                      Text(
                        '${item['category']?.toString().replaceAll('_', ' ') ?? ''}${student.isEmpty ? '' : ' · ${student['full_name']}'}',
                        style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
                      ),
                    ],
                  ),
                ),
                StatusChip(status),
              ],
            ),
            const SizedBox(height: 14),
            Text(item['description']?.toString() ?? '', style: const TextStyle(height: 1.45)),
            const SizedBox(height: 12),
            Wrap(
              spacing: 18,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                InfoLine(icon: Icons.phone_outlined, text: item['contact_phone']?.toString() ?? ''),
                if (((item['priority'] ?? 'normal').toString()) == 'high')
                  InfoLine(icon: Icons.priority_high_rounded, text: context.tr('highPriority')),
                if ((item['outcome_notes'] ?? '').toString().isNotEmpty)
                  InfoLine(icon: Icons.notes_rounded, text: item['outcome_notes'].toString()),
              ],
            ),
            if (staff) ...[
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  if ((item['contact_phone'] ?? '').toString().trim().isNotEmpty)
                    OutlinedButton.icon(
                      onPressed: () => onCall(item['contact_phone']?.toString()),
                      icon: const Icon(Icons.call_rounded),
                      label: Text(context.tr('callNow')),
                    ),
                  if (next != null)
                    FilledButton.tonal(
                      onPressed: busy ? null : () => onAdvance(next),
                      child: Text(
                        next == 'acknowledged'
                            ? context.tr('acknowledge')
                            : next == 'in_progress'
                                ? context.tr('startWorking')
                                : context.tr('complete'),
                      ),
                    ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _ContactDialog extends ConsumerStatefulWidget {
  const _ContactDialog();

  @override
  ConsumerState<_ContactDialog> createState() => _ContactDialogState();
}

class _ContactDialogState extends ConsumerState<_ContactDialog> {
  final _description = TextEditingController();
  final _phone = TextEditingController();
  final _form = GlobalKey<FormState>();
  List<Map<String, dynamic>> _children = const [];
  String? _studentId;
  String _category = 'academic_progress';
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadChildren();
  }

  Future<void> _loadChildren() async {
    try {
      final children = asListOfMaps(await ref.read(apiProvider).get('/parents/children'));
      if (!mounted) return;
      setState(() {
        _children = children;
        _studentId = children.isEmpty ? null : children.first['id'].toString();
      });
    } catch (_) {
      // The request can still be sent without a student selection.
    }
  }

  @override
  void dispose() {
    _description.dispose();
    _phone.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(apiProvider).post('/contact-requests', data: {
        'category': _category,
        'description': _description.text.trim(),
        'contact_phone': _phone.text.trim(),
        if (_studentId != null) 'student_id': _studentId,
      });
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = error.message;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(context.tr('contactConsultant')),
      content: SizedBox(
        width: 450,
        child: Form(
          key: _form,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (_error != null) ...[ErrorView(message: _error!), const SizedBox(height: 12)],
                if (_children.isNotEmpty)
                  DropdownButtonFormField<String>(
                    initialValue: _studentId,
                    decoration: InputDecoration(labelText: context.tr('selectChild')),
                    items: [
                      for (final child in _children)
                        DropdownMenuItem(value: child['id'].toString(), child: Text(child['full_name']?.toString() ?? 'Student')),
                    ],
                    onChanged: (value) => setState(() => _studentId = value),
                  ),
                if (_children.isNotEmpty) const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: _category,
                  decoration: InputDecoration(labelText: context.tr('category')),
                  items: [
                    DropdownMenuItem(value: 'academic_progress', child: Text(context.tr('academicProgress'))),
                    DropdownMenuItem(value: 'study_habits', child: Text(context.tr('studyHabits'))),
                    DropdownMenuItem(value: 'appointment_issue', child: Text(context.tr('appointmentIssue'))),
                    DropdownMenuItem(value: 'general_consultation', child: Text(context.tr('general'))),
                    DropdownMenuItem(value: 'other', child: Text(context.tr('other'))),
                  ],
                  onChanged: (value) => setState(() => _category = value ?? 'academic_progress'),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _phone,
                  keyboardType: TextInputType.phone,
                  decoration: InputDecoration(labelText: context.tr('phone')),
                  validator: (value) => (value ?? '').trim().length < 5 ? context.tr('enterContactNumber') : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _description,
                  maxLines: 4,
                  decoration: InputDecoration(labelText: context.tr('description')),
                  validator: (value) => (value ?? '').trim().length < 10 ? context.tr('descriptionTooShort') : null,
                ),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(onPressed: _busy ? null : () => Navigator.pop(context), child: Text(context.tr('cancel'))),
        FilledButton(
          onPressed: _busy ? null : _submit,
          child: _busy
              ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : Text(context.tr('sendRequest')),
        ),
      ],
    );
  }
}


String _statusLabel(BuildContext context, String value) {
  return switch (value) {
    'all' => context.tr('all'),
    'new' => context.tr('newStatus'),
    'acknowledged' => context.tr('acknowledged'),
    'in_progress' => context.tr('inProgress'),
    'contact_completed' => context.tr('completed'),
    'cancelled' => context.tr('cancelled'),
    _ => value,
  };
}
