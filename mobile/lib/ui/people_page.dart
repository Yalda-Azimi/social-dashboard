import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import 'chat_page.dart';
import 'widgets.dart';

class PeoplePage extends ConsumerStatefulWidget {
  const PeoplePage({super.key});

  @override
  ConsumerState<PeoplePage> createState() => _PeoplePageState();
}

class _PeoplePageState extends ConsumerState<PeoplePage> {
  late Future<List<Map<String, dynamic>>> _future;
  final _search = TextEditingController();
  String _query = '';
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  String get _role => ref.read(sessionProvider).role;

  Future<List<Map<String, dynamic>>> _load() async {
    final api = ref.read(apiProvider);
    if (_role == 'parent') {
      return asListOfMaps(await api.get('/parents/children'));
    }
    if (_role == 'admin') {
      return asListOfMaps(asMap(await api.get('/admin/users', query: {'page_size': 100}))['items']);
    }
    if (_role == 'consultant') {
      return asListOfMaps(await api.get('/students'));
    }
    return const [];
  }

  void _reload() => setState(() => _future = _load());

  @override
  Widget build(BuildContext context) {
    final role = ref.watch(sessionProvider).role;
    final title = switch (role) {
      'parent' => context.tr('children'),
      'admin' => context.tr('users'),
      'consultant' => context.tr('students'),
      _ => context.tr('profile'),
    };
    return PageFrame(
      title: title,
      subtitle: switch (role) {
        'parent' => context.tr('peopleSubtitleParent'),
        'admin' => context.tr('peopleSubtitleAdmin'),
        'consultant' => context.tr('peopleSubtitleConsultant'),
        _ => context.tr('peopleSubtitleStudent'),
      },
      action: role == 'admin'
          ? FilledButton.icon(
              onPressed: _busy ? null : _createUser,
              icon: const Icon(Icons.person_add_alt_1_rounded),
              label: Text(context.tr('newUser')),
            )
          : IconButton.filledTonal(onPressed: _reload, icon: const Icon(Icons.refresh_rounded)),
      child: role == 'student'
          ? _SelfProfile()
          : Column(
              children: [
                TextField(
                  controller: _search,
                  decoration: InputDecoration(
                    hintText: context.tr('searchHint'),
                    prefixIcon: const Icon(Icons.search_rounded),
                    suffixIcon: _query.isEmpty
                        ? null
                        : IconButton(
                            onPressed: () {
                              _search.clear();
                              setState(() => _query = '');
                            },
                            icon: const Icon(Icons.close),
                          ),
                  ),
                  onChanged: (value) => setState(() => _query = value.trim().toLowerCase()),
                ),
                const SizedBox(height: 16),
                FutureBuilder<List<Map<String, dynamic>>>(
                  future: _future,
                  builder: (context, snapshot) {
                    if (snapshot.connectionState == ConnectionState.waiting) return const LoadingView();
                    if (snapshot.hasError) return ErrorView(message: '${snapshot.error}', onRetry: _reload);
                    final all = snapshot.data ?? const [];
                    final items = _query.isEmpty
                        ? all
                        : all.where((item) {
                            final name = (item['full_name'] ?? '').toString().toLowerCase();
                            final email = (item['email'] ?? '').toString().toLowerCase();
                            return name.contains(_query) || email.contains(_query);
                          }).toList();
                    if (items.isEmpty) {
                      return EmptyState(
                        title: context.tr('noData'),
                        icon: role == 'parent' ? Icons.family_restroom_rounded : Icons.people_outline,
                      );
                    }
                    return LayoutBuilder(
                      builder: (context, constraints) {
                        final columns = constraints.maxWidth >= 900 ? 2 : 1;
                        final width = (constraints.maxWidth - (columns - 1) * 12) / columns;
                        return Wrap(
                          spacing: 12,
                          runSpacing: 12,
                          children: [
                            for (final item in items)
                              SizedBox(
                                width: width,
                                child: _PersonCard(
                                  person: item,
                                  kind: role == 'admin' ? 'user' : role == 'parent' ? 'child' : 'student',
                                  busy: _busy,
                                  onToggle: role == 'admin' ? () => _toggleUser(item) : null,
                                  onOpen: () => _showDetails(item, role == 'admin' ? 'user' : 'student'),
                                ),
                              ),
                          ],
                        );
                      },
                    );
                  },
                ),
              ],
            ),
    );
  }

  Future<void> _toggleUser(Map<String, dynamic> user) async {
    setState(() => _busy = true);
    try {
      await ref.read(apiProvider).patch('/admin/users/${user['id']}', data: {
        'is_active': !(user['is_active'] == true),
      });
      _reload();
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _showDetails(Map<String, dynamic> item, String kind) async {
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(item['full_name']?.toString() ?? context.tr('details')),
        content: SizedBox(
          width: 430,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              InfoLine(icon: Icons.alternate_email_rounded, text: item['email']?.toString() ?? '—'),
              if ((item['phone'] ?? '').toString().isNotEmpty)
                InfoLine(icon: Icons.phone_outlined, text: item['phone'].toString()),
              if (kind == 'student') ...[
                InfoLine(icon: Icons.school_outlined, text: item['grade_level']?.toString() ?? context.tr('gradeNotSet')),
                InfoLine(icon: Icons.location_city_outlined, text: item['school']?.toString() ?? context.tr('schoolNotSet')),
                InfoLine(icon: Icons.person_pin_outlined, text: item['consultant_name']?.toString() ?? context.tr('consultantNotSet')),
                if ((item['notes_private'] ?? '').toString().isNotEmpty) ...[
                  const Divider(height: 24),
                  Text(context.tr('privateStaffNotes'), style: const TextStyle(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 6),
                  Text(item['notes_private'].toString()),
                ],
                if (asListOfMaps(item['parents']).isNotEmpty) ...[
                  const Divider(height: 24),
                  Text(context.tr('parents'), style: const TextStyle(fontWeight: FontWeight.w700)),
                  for (final parent in asListOfMaps(item['parents']))
                    InfoLine(icon: Icons.family_restroom, text: '${parent['full_name']} · ${parent['relationship_label'] ?? context.tr('guardian')}'),
                ],
              ],
              if (kind == 'user') ...[
                InfoLine(icon: Icons.badge_outlined, text: item['role']?.toString() ?? ''),
                InfoLine(icon: Icons.circle, text: item['is_active'] == true ? context.tr('activeAccount') : context.tr('disabledAccount')),
                if (item['consultant_id'] != null)
                  InfoLine(icon: Icons.person_pin_outlined, text: context.tr('consultantLinked')),
              ],
            ],
          ),
        ),
        actions: [
          if ((kind == 'student' && (_role == 'consultant' || _role == 'admin')) || (kind == 'child' && _role == 'parent'))
            TextButton.icon(
              onPressed: () async {
                Navigator.pop(context);
                if (_role == 'parent') {
                  await _startChatForParentChild(item);
                } else {
                  await _startChatWithStudent(item);
                }
              },
              icon: const Icon(Icons.chat_bubble_outline_rounded),
              label: Text(context.tr('messages')),
            ),
          TextButton(onPressed: () => Navigator.pop(context), child: Text(context.tr('close'))),
        ],
      ),
    );
  }



  Future<void> _startChatForParentChild(Map<String, dynamic> child) async {
    try {
      final convo = asMap(await ref.read(apiProvider).post(
        '/chat/conversations/start?student_id=${Uri.encodeComponent(child['id'].toString())}',
      ));
      if (!mounted) return;
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ChatThreadPage(conversation: convo)));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }
  Future<void> _startChatWithStudent(Map<String, dynamic> student) async {
    try {
      final api = ref.read(apiProvider);
      final convo = asMap(await api.post('/chat/conversations', data: {
        'participant_id': student['id'],
        'student_id': student['id'],
      }));
      if (!mounted) return;
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ChatThreadPage(conversation: convo)));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }
  Future<void> _createUser() async {
    final created = await showDialog<bool>(
      context: context,
      builder: (_) => const _CreateUserDialog(),
    );
    if (created == true && mounted) _reload();
  }
}

class _PersonCard extends StatelessWidget {
  const _PersonCard({
    required this.person,
    required this.kind,
    required this.busy,
    this.onToggle,
    required this.onOpen,
  });

  final Map<String, dynamic> person;
  final String kind;
  final bool busy;
  final VoidCallback? onToggle;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final active = person['is_active'] != false;
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(22),
        onTap: onOpen,
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  AvatarCircle(name: person['full_name']?.toString(), size: 46),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(person['full_name']?.toString() ?? '—', style: Theme.of(context).textTheme.titleMedium),
                        Text(
                          person['email']?.toString() ?? '',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
                        ),
                      ],
                    ),
                  ),
                  if (kind == 'user')
                    StatusChip((person['role'] ?? '').toString())
                  else if (kind == 'student')
                    StatusChip(active ? 'confirmed' : 'cancelled')
                  else
                    const Icon(Icons.chevron_right_rounded),
                ],
              ),
              const SizedBox(height: 14),
              if (kind == 'child')
                Text(
                  '${person['relationship_label'] ?? context.tr('guardian')} · ${person['grade_level'] ?? context.tr('gradeNotSet')}',
                  style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
                ),
              if (kind == 'student')
                Text(
                  '${person['grade_level'] ?? context.tr('gradeNotSet')} · ${person['school'] ?? context.tr('schoolNotSet')}',
                  style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
                ),
              if (kind == 'user') ...[
                Row(
                  children: [
                    Text(
                      active ? context.tr('active') : context.tr('disabled'),
                      style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: active ? scheme.primary : scheme.error),
                    ),
                    const Spacer(),
                    if (onToggle != null)
                      Switch(value: active, onChanged: busy ? null : (_) => onToggle!()),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _SelfProfile extends ConsumerStatefulWidget {
  const _SelfProfile();

  @override
  ConsumerState<_SelfProfile> createState() => _SelfProfileState();
}

class _SelfProfileState extends ConsumerState<_SelfProfile> {
  late Future<Map<String, dynamic>> _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<Map<String, dynamic>> _load() async {
    return asMap(await ref.read(apiProvider).get('/users/me'));
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Map<String, dynamic>>(
      future: _future,
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) return const LoadingView();
        if (snapshot.hasError) return ErrorView(message: '${snapshot.error}');
        final profile = snapshot.data ?? const {};
        final user = asMap(profile['user']);
        final student = asMap(profile['student_profile']);
        return Card(
          child: Padding(
            padding: const EdgeInsets.all(26),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    AvatarCircle(name: user['full_name']?.toString(), size: 64),
                    const SizedBox(width: 16),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(user['full_name']?.toString() ?? '', style: Theme.of(context).textTheme.headlineSmall),
                          Text(user['email']?.toString() ?? '', style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant)),
                          const SizedBox(height: 6),
                          Chip(label: Text((user['role'] ?? 'student').toString().toUpperCase())),
                        ],
                      ),
                    ),
                  ],
                ),
                const Divider(height: 36),
                InfoLine(icon: Icons.school_outlined, text: student['grade_level']?.toString() ?? context.tr('gradeNotSet')),
                InfoLine(icon: Icons.location_city_outlined, text: student['school']?.toString() ?? context.tr('schoolNotSet')),
                if ((student['consultant_name'] ?? '').toString().isNotEmpty)
                  InfoLine(icon: Icons.person_pin_outlined, text: '${context.tr('consultantFallback')}: ${student['consultant_name']}'),
                if ((user['username'] ?? '').toString().isNotEmpty)
                  InfoLine(icon: Icons.alternate_email_rounded, text: '@${user['username']}'),
                InfoLine(icon: Icons.language_rounded, text: '${context.tr('interfaceLanguage')}: ${context.tr(user['locale'] == 'en' ? 'english' : 'persian')}'),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _CreateUserDialog extends ConsumerStatefulWidget {
  const _CreateUserDialog();

  @override
  ConsumerState<_CreateUserDialog> createState() => _CreateUserDialogState();
}

class _CreateUserDialogState extends ConsumerState<_CreateUserDialog> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController(text: 'Start1234!');
  final _grade = TextEditingController();
  String _role = 'student';
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _email.dispose();
    _password.dispose();
    _grade.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(apiProvider).post('/admin/users', data: {
        'email': _email.text.trim(),
        'full_name': _name.text.trim(),
        'password': _password.text,
        'role': _role,
        if (_role == 'student' && _grade.text.trim().isNotEmpty) 'grade_level': _grade.text.trim(),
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
      title: Text(context.tr('createUser')),
      content: SizedBox(
        width: 430,
        child: Form(
          key: _form,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (_error != null) ...[ErrorView(message: _error!), const SizedBox(height: 12)],
                TextFormField(
                  controller: _name,
                  decoration: InputDecoration(labelText: context.tr('fullName')),
                  validator: (value) => (value ?? '').trim().length < 2 ? context.tr('enterName') : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _email,
                  keyboardType: TextInputType.emailAddress,
                  decoration: InputDecoration(labelText: context.tr('email')),
                  validator: (value) => (value ?? '').contains('@') ? null : context.tr('enterValidEmail'),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: _password,
                  decoration: InputDecoration(labelText: context.tr('initialPassword')),
                  validator: (value) => (value ?? '').length < 8 ? context.tr('passwordMin8') : null,
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: _role,
                  decoration: InputDecoration(labelText: context.tr('role')),
                  items: [
                    DropdownMenuItem(value: 'student', child: Text(context.tr('roleStudent'))),
                    DropdownMenuItem(value: 'parent', child: Text(context.tr('roleParent'))),
                    DropdownMenuItem(value: 'consultant', child: Text(context.tr('roleConsultant'))),
                    DropdownMenuItem(value: 'admin', child: Text(context.tr('roleAdmin'))),
                  ],
                  onChanged: (value) => setState(() => _role = value ?? 'student'),
                ),
                if (_role == 'student') ...[
                  const SizedBox(height: 12),
                  TextField(controller: _grade, decoration: InputDecoration(labelText: context.tr('gradeLevelOptional'))),
                ],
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
              : Text(context.tr('create')),
        ),
      ],
    );
  }
}
