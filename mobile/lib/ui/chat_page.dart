import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import 'widgets.dart';

class ChatPage extends ConsumerStatefulWidget {
  const ChatPage({super.key});

  @override
  ConsumerState<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends ConsumerState<ChatPage> {
  late Future<List<Map<String, dynamic>>> _future;

  @override
  void initState() {
    super.initState();
    final role = ref.read(sessionProvider).role;
    if (role == 'consultant' || role == 'student' || role == 'parent') {
      _future = _load();
    } else {
      _future = Future.value(const <Map<String, dynamic>>[]);
    }
  }

  Future<List<Map<String, dynamic>>> _load() async {
    final data = await ref.read(apiProvider).get('/chat/conversations');
    return asListOfMaps(data);
  }

  void _reload() {
    setState(() {
      _future = _load();
    });
  }

  Future<void> _startNew() async {
    final role = ref.read(sessionProvider).role;
    if (role == 'consultant') {
      await _consultantStart();
    } else {
      await _participantStart();
    }
  }

  Future<void> _participantStart() async {
    try {
      final role = ref.read(sessionProvider).role;
      dynamic convo;
      if (role == 'parent') {
        final children = asListOfMaps(await ref.read(apiProvider).get('/parents/children'));
        if (!mounted) return;
        if (children.isEmpty) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(context.tr('noLinkedChildrenTitle'))));
          return;
        }
        Map<String, dynamic> child = children.first;
        if (children.length > 1) {
          final picked = await showModalBottomSheet<Map<String, dynamic>>(
            context: context,
            showDragHandle: true,
            builder: (ctx) => SafeArea(
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  Text(ctx.tr('children'), style: Theme.of(ctx).textTheme.titleLarge),
                  const SizedBox(height: 8),
                  for (final c in children)
                    ListTile(
                      leading: AvatarCircle(name: c['full_name']?.toString()),
                      title: Text(c['full_name']?.toString() ?? ctx.tr('studentFallback')),
                      subtitle: Text(c['grade_level']?.toString() ?? ''),
                      onTap: () => Navigator.pop(ctx, c),
                    ),
                ],
              ),
            ),
          );
          if (picked == null) return;
          child = picked;
        }
        convo = asMap(await ref.read(apiProvider).post('/chat/conversations/start?student_id=${Uri.encodeComponent(child['id'].toString())}'));
      } else {
        convo = asMap(await ref.read(apiProvider).post('/chat/conversations/start'));
      }
      if (!mounted) return;
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ChatThreadPage(conversation: asMap(convo))));
      _reload();
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  Future<void> _consultantStart() async {
    // Load assigned students and their parents.
    try {
      final students = asListOfMaps(await ref.read(apiProvider).get('/students'));
      if (!mounted) return;
      final picked = await showModalBottomSheet<Map<String, dynamic>>(
        context: context,
        showDragHandle: true,
        builder: (ctx) => SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Text(ctx.tr('startChat'), style: Theme.of(ctx).textTheme.titleLarge),
              const SizedBox(height: 8),
              for (final s in students) ...[
                ListTile(
                  leading: const Icon(Icons.school_rounded),
                  title: Text(s['full_name']?.toString() ?? ctx.tr('studentFallback')),
                  subtitle: Text(ctx.tr('chatWithStudent')),
                  onTap: () => Navigator.pop(ctx, {
                    'participant_id': s['id'],
                    'student_id': s['id'],
                    'label': s['full_name']?.toString() ?? '',
                  }),
                ),
                for (final p in asListOfMaps(s['parents']))
                  ListTile(
                    leading: const Icon(Icons.family_restroom_rounded),
                    title: Text(p['full_name']?.toString() ?? ctx.tr('roleParent')),
                    subtitle: Text('${ctx.tr('chatWithParent')} · ${s['full_name'] ?? ''}'),
                    onTap: () => Navigator.pop(ctx, {
                      'participant_id': p['id'],
                      'student_id': s['id'],
                      'label': '${p['full_name'] ?? ''} (${s['full_name'] ?? ''})',
                    }),
                  ),
                const Divider(),
              ],
            ],
          ),
        ),
      );
      if (picked == null) return;
      final convo = asMap(await ref.read(apiProvider).post('/chat/conversations', data: {
        'participant_id': picked['participant_id'],
        'student_id': picked['student_id'],
      }));
      if (!mounted) return;
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ChatThreadPage(conversation: convo)));
      _reload();
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final role = ref.watch(sessionProvider).role;
    if (role != 'consultant' && role != 'student' && role != 'parent') {
      return PageFrame(
        title: context.tr('messages'),
        subtitle: context.tr('messagesSubtitle'),
        child: EmptyState(title: context.tr('messages'), body: context.tr('messagesNotAvailableForRole'), icon: Icons.forum_outlined),
      );
    }
    return PageFrame(
      title: context.tr('messages'),
      subtitle: context.tr('messagesSubtitle'),
      action: FilledButton.icon(
        onPressed: _startNew,
        icon: const Icon(Icons.add_comment_rounded),
        label: Text(context.tr('startChat')),
      ),
      child: RefreshIndicator(
        onRefresh: () async => _reload(),
        child: FutureBuilder<List<Map<String, dynamic>>>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) return const LoadingView();
            if (snapshot.hasError) return ErrorView(message: '${snapshot.error}', onRetry: _reload);
            final items = snapshot.data ?? const [];
            if (items.isEmpty) {
              return EmptyState(
                title: context.tr('noMessages'),
                body: context.tr('startChatHint'),
                icon: Icons.chat_bubble_outline_rounded,
                action: FilledButton.tonal(onPressed: _startNew, child: Text(context.tr('startChat'))),
              );
            }
            return ListView.separated(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: items.length,
              separatorBuilder: (_, _) => const SizedBox(height: 10),
              itemBuilder: (context, i) {
                final c = items[i];
                final unread = asInt(c['unread_count']);
                final label = (c['label'] ?? c['other_user']?['full_name'] ?? '').toString();
                return Card(
                  child: ListTile(
                    leading: AvatarCircle(name: label),
                    title: Text(label, style: TextStyle(fontWeight: unread > 0 ? FontWeight.w800 : FontWeight.w600)),
                    subtitle: Text(
                      (c['last_message_preview'] ?? context.tr('noMessagesYet')).toString(),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    trailing: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        if (unread > 0)
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                            decoration: BoxDecoration(color: Theme.of(context).colorScheme.primary, borderRadius: BorderRadius.circular(999)),
                            child: Text('$unread', style: TextStyle(color: Theme.of(context).colorScheme.onPrimary, fontSize: 11, fontWeight: FontWeight.w700)),
                          ),
                        const SizedBox(height: 4),
                        Text(_fmtTime(c['last_message_at']?.toString()), style: TextStyle(fontSize: 11, color: Theme.of(context).colorScheme.onSurfaceVariant)),
                      ],
                    ),
                    onTap: () async {
                      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => ChatThreadPage(conversation: c)));
                      _reload();
                    },
                  ),
                );
              },
            );
          },
        ),
      ),
    );
  }
}

class ChatThreadPage extends ConsumerStatefulWidget {
  const ChatThreadPage({super.key, required this.conversation});
  final Map<String, dynamic> conversation;

  @override
  ConsumerState<ChatThreadPage> createState() => _ChatThreadPageState();
}

class _ChatThreadPageState extends ConsumerState<ChatThreadPage> {
  late Future<List<Map<String, dynamic>>> _future;
  final _controller = TextEditingController();
  final _scroll = ScrollController();
  bool _sending = false;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  @override
  void dispose() {
    _controller.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<List<Map<String, dynamic>>> _load() async {
    final id = widget.conversation['id'];
    final data = await ref.read(apiProvider).get('/chat/conversations/$id/messages');
    return asListOfMaps(data);
  }

  Future<void> _send() async {
    final text = _controller.text.trim();
    if (text.isEmpty || _sending) return;
    setState(() => _sending = true);
    try {
      await ref.read(apiProvider).post('/chat/conversations/${widget.conversation['id']}/messages', data: {'body': text});
      _controller.clear();
      setState(() => _future = _load());
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final label = (widget.conversation['label'] ?? widget.conversation['other_user']?['full_name'] ?? context.tr('messages')).toString();
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: Text(label), actions: [IconButton(onPressed: () => setState(() => _future = _load()), icon: const Icon(Icons.refresh_rounded))]),
      body: Column(
        children: [
          Expanded(
            child: FutureBuilder<List<Map<String, dynamic>>>(
              future: _future,
              builder: (context, snapshot) {
                if (snapshot.connectionState == ConnectionState.waiting) return const LoadingView();
                if (snapshot.hasError) return ErrorView(message: '${snapshot.error}', onRetry: () => setState(() => _future = _load()));
                final msgs = snapshot.data ?? const [];
                if (msgs.isEmpty) return Center(child: Text(context.tr('noMessagesYet'), style: TextStyle(color: scheme.onSurfaceVariant)));
                return ListView.builder(
                  controller: _scroll,
                  padding: const EdgeInsets.all(16),
                  itemCount: msgs.length,
                  itemBuilder: (context, i) {
                    final m = msgs[i];
                    final mine = m['is_mine'] == true;
                    return Align(
                      alignment: mine ? AlignmentDirectional.centerEnd : AlignmentDirectional.centerStart,
                      child: Container(
                        constraints: const BoxConstraints(maxWidth: 520),
                        margin: const EdgeInsets.symmetric(vertical: 4),
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        decoration: BoxDecoration(
                          color: mine ? scheme.primaryContainer : scheme.surfaceContainerHighest,
                          borderRadius: BorderRadius.circular(16),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text((m['body'] ?? '').toString(), style: TextStyle(color: mine ? scheme.onPrimaryContainer : scheme.onSurface)),
                            const SizedBox(height: 4),
                            Text(_fmtTime(m['created_at']?.toString()), style: TextStyle(fontSize: 10, color: scheme.onSurfaceVariant)),
                          ],
                        ),
                      ),
                    );
                  },
                );
              },
            ),
          ),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _controller,
                      minLines: 1,
                      maxLines: 5,
                      decoration: InputDecoration(hintText: context.tr('typeMessage'), border: OutlineInputBorder(borderRadius: BorderRadius.circular(14))),
                      onSubmitted: (_) => _send(),
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton.filled(onPressed: _sending ? null : _send, icon: _sending ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.send_rounded)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

String _fmtTime(String? raw) {
  if (raw == null || raw.isEmpty) return '';
  final dt = DateTime.tryParse(raw)?.toLocal();
  if (dt == null) return '';
  final now = DateTime.now();
  if (dt.year == now.year && dt.month == now.month && dt.day == now.day) {
    return '${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
  }
  return '${dt.month}/${dt.day} ${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
}
