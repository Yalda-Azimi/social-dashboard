import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import 'widgets.dart';

class ReportsPage extends ConsumerStatefulWidget {
  const ReportsPage({super.key});

  @override
  ConsumerState<ReportsPage> createState() => _ReportsPageState();
}

class _ReportsPageState extends ConsumerState<ReportsPage> {
  List<Map<String, dynamic>> _students = const [];
  String? _selectedStudentId;
  late Future<List<Map<String, dynamic>>> _future;
  bool _initialising = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _future = Future.value(const []);
    _initialise();
  }

  String get _role => ref.read(sessionProvider).role;

  Future<void> _initialise() async {
    setState(() {
      _initialising = true;
      _error = null;
    });
    try {
      if (_role == 'parent') {
        _students = asListOfMaps(await ref.read(apiProvider).get('/parents/children'));
      } else if (_role == 'consultant' || _role == 'admin') {
        _students = asListOfMaps(await ref.read(apiProvider).get('/students'));
      }
      _selectedStudentId = _students.isEmpty ? null : _students.first['id'].toString();
      if (!mounted) return;
      setState(() {
        _initialising = false;
        _future = _loadReports();
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _initialising = false;
        _error = error.message;
      });
    }
  }

  Future<List<Map<String, dynamic>>> _loadReports() async {
    final api = ref.read(apiProvider);
    final role = _role;
    if (role == 'student') {
      return asListOfMaps(asMap(await api.get('/study-reports/me', query: {'page_size': 60}))['items']);
    }
    if (_selectedStudentId == null) return const [];
    if (role == 'parent') {
      return asListOfMaps(asMap(await api.get(
        '/parents/children/$_selectedStudentId/reports',
        query: {'page_size': 60},
      ))['items']);
    }
    return asListOfMaps(asMap(await api.get(
      '/study-reports/student/$_selectedStudentId',
      query: {'page_size': 60},
    ))['items']);
  }

  void _reload() => setState(() => _future = _loadReports());

  Future<void> _openForm({Map<String, dynamic>? report}) async {
    final saved = await showDialog<bool>(
      context: context,
      builder: (_) => _ReportFormDialog(report: report),
    );
    if (saved == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(context.tr('reportSaved'))));
      _reload();
    }
  }

  Future<void> _editPrivateNotes(Map<String, dynamic> report) async {
    final controller = TextEditingController(text: (report['consultant_private_notes'] ?? '').toString());
    final notes = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('consultantPrivateNotes')),
        content: SizedBox(
          width: 430,
          child: TextField(
            controller: controller,
            maxLines: 6,
            decoration: InputDecoration(labelText: context.tr('privateNotes'), hintText: context.tr('privateNotesHint')),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(context.tr('cancel'))),
          FilledButton(onPressed: () => Navigator.pop(context, controller.text.trim()), child: Text(context.tr('save'))),
        ],
      ),
    );
    if (notes == null || !mounted) return;
    try {
      await ref.read(apiProvider).patch('/study-reports/${report['id']}/private-notes', data: {'notes': notes});
      if (!mounted) return;
      _reload();
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final role = ref.watch(sessionProvider).role;
    return PageFrame(
      title: context.tr('reports'),
      subtitle: role == 'student'
          ? context.tr('reportsSubtitleStudent')
          : role == 'parent'
              ? context.tr('reportsSubtitleParent')
              : context.tr('reportsSubtitleConsultant'),
      action: role == 'student'
          ? FilledButton.icon(
              onPressed: () => _openForm(),
              icon: const Icon(Icons.add_rounded),
              label: Text(context.tr('newReport')),
            )
          : IconButton.filledTonal(onPressed: _reload, icon: const Icon(Icons.refresh_rounded)),
      child: _initialising
          ? const LoadingView()
          : _error != null
              ? ErrorView(message: _error!, onRetry: _initialise)
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (role == 'student') ...[
                      _ReportDeadlineBanner(),
                      const SizedBox(height: 12),
                    ],
                    if (role != 'student' && _students.isNotEmpty) ...[
                      DropdownButtonFormField<String>(
                        initialValue: _selectedStudentId,
                        decoration: InputDecoration(labelText: context.tr('student'), prefixIcon: const Icon(Icons.person_outline)),
                        items: [
                          for (final student in _students)
                            DropdownMenuItem(
                              value: student['id'].toString(),
                              child: Text(student['full_name']?.toString() ?? context.tr('studentFallback')),
                            ),
                        ],
                        onChanged: (value) {
                          setState(() {
                            _selectedStudentId = value;
                            _future = _loadReports();
                          });
                        },
                      ),
                      const SizedBox(height: 16),
                    ],
                    FutureBuilder<List<Map<String, dynamic>>>(
                      future: _future,
                      builder: (context, snapshot) {
                        if (snapshot.connectionState == ConnectionState.waiting) return const LoadingView();
                        if (snapshot.hasError) return ErrorView(message: '${snapshot.error}', onRetry: _reload);
                        final reports = snapshot.data ?? const [];
                        if (reports.isEmpty) {
                          return EmptyState(
                            title: context.tr('noReports'),
                            body: role == 'student' ? context.tr('noReportsStudent') : null,
                            icon: Icons.menu_book_outlined,
                          );
                        }
                        return Column(
                          children: [
                            for (final report in reports)
                              Padding(
                                padding: const EdgeInsets.only(bottom: 12),
                                child: _ReportCard(
                                  report: report,
                                  role: role,
                                  onEdit: report['can_edit'] == true ? () => _openForm(report: report) : null,
                                  onPrivateNotes: role == 'consultant' || role == 'admin'
                                      ? () => _editPrivateNotes(report)
                                      : null,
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

class _ReportCard extends StatelessWidget {
  const _ReportCard({
    required this.report,
    required this.role,
    this.onEdit,
    this.onPrivateNotes,
  });

  final Map<String, dynamic> report;
  final String role;
  final VoidCallback? onEdit;
  final VoidCallback? onPrivateNotes;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final subjects = asListOfMaps(report['subjects']);
    final visibility = asMap(report['details_visibility']);
    final hiddenMinutes = report['study_minutes'] == null;
    final notes = report['notes']?.toString();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 48,
                  height: 48,
                  decoration: BoxDecoration(
                    color: scheme.primaryContainer,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Icon(Icons.menu_book_rounded, color: scheme.onPrimaryContainer),
                ),
                const SizedBox(width: 13),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        formatDate(report['report_date']?.toString(), pattern: 'EEEE, MMM d'),
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      Text(
                        role == 'parent' ? context.tr('sharedReport') : asMap(report['student'])['full_name']?.toString() ?? '',
                        style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
                      ),
                    ],
                  ),
                ),
                if (onEdit != null)
                  IconButton(onPressed: onEdit, tooltip: context.tr('editReport'), icon: const Icon(Icons.edit_outlined)),
                if (onPrivateNotes != null)
                  IconButton(onPressed: onPrivateNotes, tooltip: context.tr('privateNotes'), icon: const Icon(Icons.lock_outline_rounded)),
              ],
            ),
            const SizedBox(height: 16),
            Wrap(
              spacing: 20,
              runSpacing: 12,
              children: [
                _Stat(context.tr('studyTime'), hiddenMinutes ? context.tr('hidden') : '${asInt(report['study_minutes'])} ${context.tr('minutesUnit')}'),
                _Stat(context.tr('multipleChoice'), report['multiple_choice_count'] == null ? context.tr('hidden') : '${asInt(report['multiple_choice_count'])}'),
                _Stat(context.tr('descriptive'), report['descriptive_count'] == null ? context.tr('hidden') : '${asInt(report['descriptive_count'])}'),
              ],
            ),
            if (subjects.isNotEmpty) ...[
              const SizedBox(height: 14),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final subject in subjects)
                    Chip(label: Text('${subject['subject_name']} · ${subject['minutes']} ${context.tr('minutesUnit')}')),
                ],
              ),
            ],
            if (notes != null && notes.isNotEmpty) ...[
              const SizedBox(height: 14),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: scheme.surfaceContainerLow,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(notes, style: const TextStyle(fontSize: 13, height: 1.45)),
              ),
            ],
            if (role == 'parent' && visibility.isNotEmpty) ...[
              const SizedBox(height: 12),
              Text(
                context.tr('visibilityNote'),
                style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant),
              ),
            ],
            if (onPrivateNotes != null && (report['consultant_private_notes'] ?? '').toString().isNotEmpty) ...[
              const SizedBox(height: 12),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFB26A2C).withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  '${context.tr('privateLabel')} ${report['consultant_private_notes']}',
                  style: const TextStyle(fontSize: 12),
                ),
              ),
            ],
            if (role == 'student' && report['can_edit'] == false) ...[
              const SizedBox(height: 12),
              Text(
                context.tr('editWindowClosed'),
                style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat(this.label, this.value);
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: Theme.of(context).colorScheme.onSurfaceVariant)),
        const SizedBox(height: 2),
        Text(value, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
      ],
    );
  }
}



class _ReportDeadlineBanner extends ConsumerWidget {
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    return FutureBuilder<dynamic>(
      future: ref.read(apiProvider).get('/study-reports/me/status'),
      builder: (context, snapshot) {
        if (!snapshot.hasData) return const SizedBox.shrink();
        final data = asMap(snapshot.data);
        final open = data['is_open'] == true;
        final deadline = data['deadline_at']?.toString();
        final dt = DateTime.tryParse(deadline ?? '')?.toLocal();
        final time = dt == null ? '' : '${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
        final color = open ? scheme.primary : scheme.error;
        return Container(
          width: double.infinity,
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.08),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: color.withValues(alpha: 0.25)),
          ),
          child: Row(
            children: [
              Icon(open ? Icons.schedule_rounded : Icons.lock_clock_rounded, color: color),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  open
                      ? (time.isEmpty ? context.tr('reportWindowOpen') : context.trp('reportDeadlineOpen', {'time': time}))
                      : context.tr('reportWindowClosed'),
                  style: TextStyle(color: color, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
class _ReportFormDialog extends ConsumerStatefulWidget {
  const _ReportFormDialog({this.report});
  final Map<String, dynamic>? report;

  @override
  ConsumerState<_ReportFormDialog> createState() => _ReportFormDialogState();
}

class _ReportFormDialogState extends ConsumerState<_ReportFormDialog> {
  late final TextEditingController _minutes;
  late final TextEditingController _choice;
  late final TextEditingController _descriptive;
  late final TextEditingController _notes;
  late final TextEditingController _subject;
  late final TextEditingController _subjectMinutes;
  late DateTime _date;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final report = widget.report;
    _minutes = TextEditingController(text: '${asInt(report?['study_minutes'], 60)}');
    _choice = TextEditingController(text: '${asInt(report?['multiple_choice_count'])}');
    _descriptive = TextEditingController(text: '${asInt(report?['descriptive_count'])}');
    _notes = TextEditingController(text: (report?['notes'] ?? '').toString());
    final subjects = asListOfMaps(report?['subjects']);
    _subject = TextEditingController(text: subjects.isEmpty ? '' : subjects.first['subject_name'].toString());
    _subjectMinutes = TextEditingController(text: subjects.isEmpty ? '0' : '${asInt(subjects.first['minutes'])}');
    _date = DateTime.tryParse('${report?['report_date'] ?? ''}') ?? DateTime.now();
  }

  @override
  void dispose() {
    _minutes.dispose();
    _choice.dispose();
    _descriptive.dispose();
    _notes.dispose();
    _subject.dispose();
    _subjectMinutes.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final subjectName = _subject.text.trim();
    String ymd(DateTime d) =>
        '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
    final payload = {
      'report_date': ymd(_date),
      'study_minutes': int.tryParse(_minutes.text) ?? 0,
      'multiple_choice_count': int.tryParse(_choice.text) ?? 0,
      'descriptive_count': int.tryParse(_descriptive.text) ?? 0,
      if (_notes.text.trim().isNotEmpty) 'notes': _notes.text.trim(),
      'subjects': subjectName.isEmpty
          ? []
          : [
              {'subject_name': subjectName, 'minutes': int.tryParse(_subjectMinutes.text) ?? 0},
            ],
    };
    try {
      final api = ref.read(apiProvider);
      if (widget.report == null) {
        await api.post('/study-reports', data: payload);
      } else {
        await api.put('/study-reports/${widget.report!['id']}', data: payload);
      }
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
      title: Text(widget.report == null ? context.tr('newReport') : context.tr('editReport')),
      content: SizedBox(
        width: 460,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (_error != null) ...[
                ErrorView(message: _error!),
                const SizedBox(height: 12),
              ],
              InkWell(
                onTap: () async {
                  final picked = await showDatePicker(
                    context: context,
                    firstDate: DateTime.now().subtract(const Duration(days: 60)),
                    lastDate: DateTime.now(),
                    initialDate: _date,
                  );
                  if (picked != null) setState(() => _date = picked);
                },
                child: InputDecorator(
                  decoration: InputDecoration(labelText: context.tr('reportDate'), prefixIcon: const Icon(Icons.calendar_today_outlined)),
                  child: Text(DateFormat('EEEE, MMM d, y').format(_date)),
                ),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(child: TextField(controller: _minutes, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: context.tr('studyMinutes')))),
                  const SizedBox(width: 12),
                  Expanded(child: TextField(controller: _choice, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: context.tr('multipleChoice')))),
                ],
              ),
              const SizedBox(height: 12),
              TextField(controller: _descriptive, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: context.tr('descriptiveQuestions'))),
              const SizedBox(height: 12),
              TextField(controller: _notes, maxLines: 3, decoration: InputDecoration(labelText: context.tr('notesOptional'))),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(flex: 2, child: TextField(controller: _subject, decoration: InputDecoration(labelText: context.tr('subjectOptional')))),
                  const SizedBox(width: 12),
                  Expanded(child: TextField(controller: _subjectMinutes, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: context.tr('minutes')))),
                ],
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(onPressed: _busy ? null : () => Navigator.pop(context), child: Text(context.tr('cancel'))),
        FilledButton(
          onPressed: _busy ? null : _save,
          child: _busy
              ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : Text(context.tr('save')),
        ),
      ],
    );
  }
}
