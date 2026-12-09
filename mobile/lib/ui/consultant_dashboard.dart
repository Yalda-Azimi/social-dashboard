import 'dart:async';

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import '../core/theme.dart';
import 'widgets.dart';

/// The consultant workspace: a live overview of today's sessions, the report
/// queue, weekly compliance and parent follow-ups, built entirely from the
/// `/dashboard/me` payload.
class ConsultantDashboard extends ConsumerStatefulWidget {
  const ConsultantDashboard({
    super.key,
    required this.data,
    required this.onRefresh,
  });

  final Map<String, dynamic> data;
  final VoidCallback onRefresh;

  @override
  ConsumerState<ConsultantDashboard> createState() =>
      _ConsultantDashboardState();
}

class _ConsultantDashboardState extends ConsumerState<ConsultantDashboard> {
  bool _reminding = false;
  String _statusFilter = 'all';

  Future<void> _remindMissing() async {
    setState(() => _reminding = true);
    try {
      final res = asMap(
        await ref
            .read(apiProvider)
            .post('/notifications/remind-missing-reports'),
      );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            res['message']?.toString() ?? context.tr('remindersSent'),
          ),
        ),
      );
      widget.onRefresh();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    } finally {
      if (mounted) setState(() => _reminding = false);
    }
  }

  Future<void> _call(String? rawPhone) async {
    final phone = (rawPhone ?? '').trim();
    if (phone.isEmpty) return;
    final uri = Uri(scheme: 'tel', path: phone);
    try {
      if (await canLaunchUrl(uri)) {
        await launchUrl(uri, mode: LaunchMode.externalApplication);
        return;
      }
    } catch (_) {
      // Fall through to the message below.
    }
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(context.tr('cannotOpenDialer'))));
  }

  void _openStudent(Map<String, dynamic> weeklyRow) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (_) => _StudentDetailSheet(row: weeklyRow),
    );
  }

  @override
  Widget build(BuildContext context) {
    final data = widget.data;
    final scheme = Theme.of(context).colorScheme;
    final weekly = asMap(data['weekly']);
    final weekRows = asListOfMaps(weekly['rows']);
    final days = _strings(weekly['days']);
    final reportStatus = asListOfMaps(data['report_status']);
    final missing = asListOfMaps(data['missing_reports']);
    final todayAppointments = asListOfMaps(data['today_appointments']);
    final upcoming = asListOfMaps(data['upcoming_appointments']);
    final pendingChanges = asListOfMaps(data['pending_appointment_changes']);
    final newContacts = asListOfMaps(data['new_contact_request_items']);
    final recentContacts = asListOfMaps(data['recent_contact_requests']);
    final submitted = asInt(data['today_submitted_reports']);
    final missingCount = asInt(data['today_missing_reports']);
    final expected = reportStatus.isEmpty
        ? submitted + missingCount
        : reportStatus.length;
    final compliance = expected == 0 ? 0.0 : submitted / expected;
    final consultantName = localName(
      context,
      data['consultant_name']?.toString(),
    );
    final title = _title(context, data['consultant_title']?.toString());
    final attentionCount =
        missing.length + pendingChanges.length + newContacts.length;
    final daily = _dailyTotals(weekRows, days.length);
    final trendSubmitted = daily.map((d) => d.submitted.toDouble()).toList();

    final filteredRows = _statusFilter == 'all'
        ? reportStatus
        : reportStatus
              .where((row) => row['status']?.toString() == _statusFilter)
              .toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _Hero(
          name: consultantName.isEmpty
              ? context.tr('consultantIdentity')
              : consultantName,
          title: title,
          compliance: compliance,
          submitted: submitted,
          expected: expected,
          students: asInt(data['total_students']),
          sessions: todayAppointments.length,
          missing: missingCount,
          onManage: () => context.go('/availability'),
        ),
        const SizedBox(height: 16),
        LayoutBuilder(
          builder: (context, constraints) {
            final columns = constraints.maxWidth >= 980
                ? 4
                : (constraints.maxWidth >= 540 ? 2 : 1);
            final width = (constraints.maxWidth - (columns - 1) * 14) / columns;
            final metrics = <Widget>[
              _LiveMetricCard(
                label: context.tr('activeStudents'),
                value: asInt(data['total_students']),
                icon: Icons.groups_rounded,
                caption: context.trp('studentsCount', {
                  'count': '${weekRows.length}',
                }),
                spark: weekRows
                    .map(
                      (row) => asDouble(asMap(row['summary'])['study_minutes']),
                    )
                    .toList(),
              ),
              _LiveMetricCard(
                label: context.tr('sessionsToday'),
                value: todayAppointments.length,
                icon: Icons.event_available_rounded,
                accent: AppColors.brand,
                caption: context.trp('sessionCount', {
                  'count': '${asInt(data['upcoming_appointments_count'])}',
                }),
              ),
              _LiveMetricCard(
                label: context.tr('reportMissing'),
                value: missingCount,
                icon: Icons.assignment_late_outlined,
                accent: missingCount > 0 ? scheme.error : scheme.primary,
                caption: missingCount > 0
                    ? context.trp('missingReportsHint', {
                        'count': '$missingCount',
                      })
                    : context.tr('allReportsSubmittedToday'),
                spark: daily.map((d) => d.missing.toDouble()).toList(),
              ),
              _LiveMetricCard(
                label: context.tr('newRequests'),
                value: asInt(data['new_contact_requests']),
                icon: Icons.mark_unread_chat_alt_outlined,
                accent: AppColors.sky,
                caption: context.trp('studentsCount', {
                  'count': '${asInt(data['pending_change_requests_count'])}',
                }),
                pulse: asInt(data['new_contact_requests']) > 0,
              ),
            ];
            return Wrap(
              spacing: 14,
              runSpacing: 14,
              children: [
                for (var i = 0; i < metrics.length; i++)
                  SizedBox(
                    width: width,
                    child: FadeSlideIn(
                      delay: Duration(milliseconds: 70 * i),
                      child: metrics[i],
                    ),
                  ),
              ],
            );
          },
        ),
        const SizedBox(height: 16),
        FadeSlideIn(
          delay: const Duration(milliseconds: 120),
          child: _DeadlineCard(deadline: asMap(data['report_deadline'])),
        ),
        const SizedBox(height: 16),
        LayoutBuilder(
          builder: (context, constraints) {
            final wide = constraints.maxWidth > 900;
            final main = Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _AttentionQueue(
                  missing: missing,
                  changes: pendingChanges,
                  contacts: newContacts,
                  reminding: _reminding,
                  count: attentionCount,
                  onRemind: missingCount == 0 ? null : _remindMissing,
                  onOpenStudent: _openStudent,
                  weekRows: weekRows,
                ),
                const SizedBox(height: 14),
                _TodayTimeline(
                  appointments: todayAppointments,
                  upcoming: upcoming,
                ),
                const SizedBox(height: 14),
                _WeeklyComplianceCard(
                  days: days,
                  rows: weekRows,
                  totals: asMap(weekly['totals']),
                  daily: daily,
                ),
                const SizedBox(height: 14),
                _StudentMatrix(
                  rows: weekRows,
                  reportStatus: filteredRows,
                  filter: _statusFilter,
                  onFilter: (value) => setState(() => _statusFilter = value),
                  onOpen: _openStudent,
                  trend: trendSubmitted,
                ),
              ],
            );
            final side = Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _RecentContacts(contacts: recentContacts, onCall: _call),
                const SizedBox(height: 14),
                _QuickActionsCard(),
              ],
            );
            if (!wide) {
              return Column(children: [main, const SizedBox(height: 14), side]);
            }
            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(flex: 7, child: main),
                const SizedBox(width: 14),
                Expanded(flex: 5, child: side),
              ],
            );
          },
        ),
      ],
    );
  }
}

String _title(BuildContext context, String? raw) {
  final value = (raw ?? '').trim();
  if (value.isEmpty) return context.tr('roleConsultant');
  final persian = RegExp(r'[\u0600-\u06FF]').hasMatch(value);
  if (persian && Localizations.localeOf(context).languageCode == 'en') {
    return context.tr('roleConsultant');
  }
  return value;
}

class _Hero extends StatelessWidget {
  const _Hero({
    required this.name,
    required this.title,
    required this.compliance,
    required this.submitted,
    required this.expected,
    required this.students,
    required this.sessions,
    required this.missing,
    required this.onManage,
  });

  final String name;
  final String title;
  final double compliance;
  final int submitted;
  final int expected;
  final int students;
  final int sessions;
  final int missing;
  final VoidCallback onManage;

  @override
  Widget build(BuildContext context) {
    final today = DateFormat('EEEE, MMMM d').format(DateTime.now());
    return FadeSlideIn(
      child: Container(
        width: double.infinity,
        decoration: BoxDecoration(
          gradient: const LinearGradient(
            colors: [AppColors.brandDeep, AppColors.brand, AppColors.sky],
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
          ),
          borderRadius: BorderRadius.circular(26),
          boxShadow: [
            BoxShadow(
              color: AppColors.brand.withValues(alpha: 0.24),
              blurRadius: 30,
              offset: const Offset(0, 14),
            ),
          ],
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(26),
          child: Stack(
            children: [
              Positioned(top: -50, right: -24, child: _Glow(size: 170)),
              Positioned(
                bottom: -80,
                left: -32,
                child: _Glow(size: 220, delay: const Duration(seconds: 2)),
              ),
              Padding(
                padding: const EdgeInsets.all(24),
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final compact = constraints.maxWidth < 640;
                    final copy = Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            PulseDot(color: Colors.white, size: 7),
                            const SizedBox(width: 8),
                            Text(
                              context.tr('liveNow').toUpperCase(),
                              style: TextStyle(
                                color: Colors.white.withValues(alpha: 0.86),
                                fontSize: 10,
                                fontWeight: FontWeight.w800,
                                letterSpacing: 1.4,
                              ),
                            ),
                            const SizedBox(width: 10),
                            Container(
                              width: 3,
                              height: 3,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                color: Colors.white.withValues(alpha: 0.5),
                              ),
                            ),
                            const SizedBox(width: 10),
                            Flexible(
                              child: Text(
                                today,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  color: Colors.white.withValues(alpha: 0.72),
                                  fontSize: 11,
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 14),
                        Text(
                          name,
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: compact ? 24 : 28,
                            height: 1.2,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -0.4,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          title,
                          style: TextStyle(
                            color: Colors.white.withValues(alpha: 0.8),
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        const SizedBox(height: 18),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            _HeroPill(
                              icon: Icons.groups_rounded,
                              value: '$students',
                              label: context.tr('students'),
                            ),
                            _HeroPill(
                              icon: Icons.event_available_rounded,
                              value: '$sessions',
                              label: context.tr('today'),
                            ),
                            _HeroPill(
                              icon: Icons.assignment_late_outlined,
                              value: '$missing',
                              label: context.tr('missing'),
                              warn: missing > 0,
                            ),
                          ],
                        ),
                        const SizedBox(height: 18),
                        FilledButton.tonalIcon(
                          onPressed: onManage,
                          style: FilledButton.styleFrom(
                            backgroundColor: Colors.white,
                            foregroundColor: AppColors.brandDeep,
                          ),
                          icon: const Icon(Icons.calendar_month_rounded),
                          label: Text(context.tr('manageAvailability')),
                        ),
                      ],
                    );
                    final ring = _ComplianceRing(
                      value: compliance,
                      submitted: submitted,
                      expected: expected,
                    );
                    if (compact) {
                      return Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [copy, const SizedBox(height: 22), ring],
                      );
                    }
                    return Row(
                      crossAxisAlignment: CrossAxisAlignment.center,
                      children: [
                        Expanded(child: copy),
                        const SizedBox(width: 24),
                        ring,
                      ],
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _HeroPill extends StatelessWidget {
  const _HeroPill({
    required this.icon,
    required this.value,
    required this.label,
    this.warn = false,
  });

  final IconData icon;
  final String value;
  final String label;
  final bool warn;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: warn ? 0.2 : 0.12),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.white.withValues(alpha: 0.18)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 16, color: Colors.white.withValues(alpha: 0.9)),
          const SizedBox(width: 8),
          if (int.tryParse(value) != null)
            AnimatedCount(
              int.parse(value),
              style: const TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.w800,
                fontSize: 15,
              ),
            )
          else
            Text(
              value,
              style: const TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.w800,
                fontSize: 15,
              ),
            ),
          const SizedBox(width: 6),
          Text(
            label,
            style: TextStyle(
              color: Colors.white.withValues(alpha: 0.75),
              fontSize: 11,
            ),
          ),
        ],
      ),
    );
  }
}

class _ComplianceRing extends StatelessWidget {
  const _ComplianceRing({
    required this.value,
    required this.submitted,
    required this.expected,
  });

  final double value;
  final int submitted;
  final int expected;

  @override
  Widget build(BuildContext context) {
    final percent = (value.clamp(0.0, 1.0) * 100).round();
    return AnimatedProgressRing(
      value: value,
      size: 132,
      strokeWidth: 12,
      color: Colors.white,
      trackColor: Colors.white.withValues(alpha: 0.18),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          AnimatedCount(
            percent,
            suffix: '%',
            style: const TextStyle(
              color: Colors.white,
              fontSize: 26,
              fontWeight: FontWeight.w800,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            context.tr('complianceRate'),
            style: TextStyle(
              color: Colors.white.withValues(alpha: 0.75),
              fontSize: 10,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            '$submitted / $expected',
            style: TextStyle(
              color: Colors.white.withValues(alpha: 0.9),
              fontSize: 11,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class _Glow extends StatefulWidget {
  const _Glow({required this.size, this.delay = Duration.zero});
  final double size;
  final Duration delay;

  @override
  State<_Glow> createState() => _GlowState();
}

class _GlowState extends State<_Glow> with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(seconds: 6),
  );
  late final Animation<double> _pulse = CurvedAnimation(
    parent: _controller,
    curve: Curves.easeInOut,
  );

  @override
  void initState() {
    super.initState();
    Future<void>.delayed(widget.delay, () {
      if (mounted) _controller.repeat(reverse: true);
    });
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _pulse,
      builder: (context, child) {
        final t = _pulse.value;
        return Transform.scale(
          scale: 1 + t * 0.12,
          child: Container(
            width: widget.size,
            height: widget.size,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: Colors.white.withValues(alpha: 0.06 + t * 0.05),
              border: Border.all(
                color: Colors.white.withValues(alpha: 0.06 + t * 0.06),
              ),
            ),
          ),
        );
      },
    );
  }
}

class _LiveMetricCard extends StatelessWidget {
  const _LiveMetricCard({
    required this.label,
    required this.value,
    required this.icon,
    this.accent,
    this.caption,
    this.spark,
    this.pulse = false,
  });

  final String label;
  final int value;
  final IconData icon;
  final Color? accent;
  final String? caption;
  final List<double>? spark;
  final bool pulse;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final color = accent ?? scheme.primary;
    final points = spark?.where((v) => v.isFinite).toList() ?? const <double>[];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(
                    color: color.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(13),
                  ),
                  child: Icon(icon, size: 20, color: color),
                ),
                const Spacer(),
                if (pulse) ...[
                  PulseDot(color: color, size: 6),
                  const SizedBox(width: 8),
                ],
                AnimatedCount(
                  value,
                  style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                    color: color,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              label,
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                color: scheme.onSurfaceVariant,
                fontWeight: FontWeight.w600,
              ),
            ),
            if (caption != null) ...[
              const SizedBox(height: 4),
              Text(
                caption!,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 11,
                  color: scheme.onSurfaceVariant,
                  height: 1.35,
                ),
              ),
            ],
            if (points.length > 1) ...[
              const SizedBox(height: 10),
              Sparkline(points, color: color, height: 30),
            ],
          ],
        ),
      ),
    );
  }
}

class _DeadlineCard extends StatefulWidget {
  const _DeadlineCard({required this.deadline});
  final Map<String, dynamic> deadline;

  @override
  State<_DeadlineCard> createState() => _DeadlineCardState();
}

class _DeadlineCardState extends State<_DeadlineCard> {
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(seconds: 30), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final data = widget.deadline;
    if (data.isEmpty) return const SizedBox.shrink();
    final scheme = Theme.of(context).colorScheme;
    final open = data['is_open'] == true;
    final at = DateTime.tryParse(data['deadline_at']?.toString() ?? '');
    final remaining = at?.difference(DateTime.now());
    final soon =
        open &&
        remaining != null &&
        remaining > Duration.zero &&
        remaining < const Duration(hours: 3);
    final color = open
        ? (soon ? scheme.tertiary : scheme.primary)
        : scheme.error;
    String countdown;
    if (!open || remaining == null || remaining <= Duration.zero) {
      countdown = context.tr('deadlineClosed');
    } else {
      countdown = context.trp('deadlineRemaining', {
        'time': _remaining(context, remaining),
      });
    }
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: LayoutBuilder(
          builder: (context, constraints) {
            final compact = constraints.maxWidth < 560;
            final leading = Row(
              children: [
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(
                    color: color.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Icon(
                    open
                        ? (soon
                              ? Icons.timer_rounded
                              : Icons.lock_clock_rounded)
                        : Icons.lock_outline_rounded,
                    color: color,
                  ),
                ),
                const SizedBox(width: 12),
                Flexible(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Flexible(
                            child: Text(
                              context.tr('reportDeadline'),
                              style: const TextStyle(
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                          ),
                          if (soon) ...[
                            const SizedBox(width: 8),
                            PulseDot(color: scheme.tertiary, size: 6),
                          ],
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${context.tr('deadlineAt')}: ${formatDateTime(data['deadline_at']?.toString())}'
                        '${(data['timezone'] ?? '').toString().isNotEmpty ? ' · ${data['timezone']}' : ''}',
                        style: TextStyle(
                          fontSize: 11,
                          color: scheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            );
            final trailing = Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(
                  countdown,
                  style: TextStyle(
                    color: color,
                    fontWeight: FontWeight.w800,
                    fontSize: 15,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  open
                      ? context.tr('deadlineOpenHint')
                      : context.tr('deadlineClosedHint'),
                  textAlign: TextAlign.end,
                  style: TextStyle(
                    fontSize: 10.5,
                    color: scheme.onSurfaceVariant,
                  ),
                ),
              ],
            );
            if (compact) {
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [leading, const SizedBox(height: 12), trailing],
              );
            }
            return Row(
              children: [
                Expanded(child: leading),
                const SizedBox(width: 16),
                Flexible(child: trailing),
              ],
            );
          },
        ),
      ),
    );
  }
}

String _remaining(BuildContext context, Duration duration) {
  final hours = duration.inHours;
  final minutes = duration.inMinutes.remainder(60);
  if (hours > 0) {
    return context.trp('hoursShort', {
      'hours': '$hours',
      'minutes': '$minutes',
    });
  }
  return context.trp('minutesShort', {'minutes': '${duration.inMinutes}'});
}

class _AttentionQueue extends StatelessWidget {
  const _AttentionQueue({
    required this.missing,
    required this.changes,
    required this.contacts,
    required this.reminding,
    required this.count,
    required this.onRemind,
    required this.onOpenStudent,
    required this.weekRows,
  });

  final List<Map<String, dynamic>> missing;
  final List<Map<String, dynamic>> changes;
  final List<Map<String, dynamic>> contacts;
  final bool reminding;
  final int count;
  final VoidCallback? onRemind;
  final void Function(Map<String, dynamic>) onOpenStudent;
  final List<Map<String, dynamic>> weekRows;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionHeader(
              context.tr('needsAttention'),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 4,
                    ),
                    decoration: BoxDecoration(
                      color: (count > 0 ? scheme.error : scheme.primary)
                          .withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Text(
                      '$count',
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 12,
                        color: count > 0 ? scheme.error : scheme.primary,
                      ),
                    ),
                  ),
                  if (onRemind != null) ...[
                    const SizedBox(width: 6),
                    IconButton(
                      tooltip: context.tr('remindMissing'),
                      onPressed: reminding ? null : onRemind,
                      icon: reminding
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.notifications_active_outlined),
                    ),
                  ],
                ],
              ),
            ),
            if (count == 0)
              _AllClear()
            else ...[
              for (var i = 0; i < missing.length; i++)
                _AttentionTile(
                  delay: Duration(milliseconds: 40 * i),
                  icon: Icons.assignment_late_outlined,
                  color: scheme.error,
                  title:
                      asMap(missing[i]['student'])['full_name']?.toString() ??
                      context.tr('studentFallback'),
                  subtitle: [
                    context.tr('reportMissing'),
                    if ((missing[i]['grade_level'] ?? '').toString().isNotEmpty)
                      missing[i]['grade_level'].toString(),
                  ].join(' · '),
                  trailing: StatusChip('missing'),
                  onTap: () => _openMatchingStudent(missing[i]),
                ),
              for (var i = 0; i < changes.length; i++)
                _AttentionTile(
                  delay: Duration(milliseconds: 40 * (missing.length + i)),
                  icon: Icons.swap_horiz_rounded,
                  color: AppColors.sky,
                  title:
                      asMap(
                        asMap(changes[i]['appointment'])['student'],
                      )['full_name']?.toString() ??
                      changes[i]['requested_by_name']?.toString() ??
                      context.tr('studentFallback'),
                  subtitle: context.trp('changeRequestAt', {
                    'time': formatDateTime(
                      changes[i]['preferred_starts_at']?.toString(),
                    ),
                  }),
                  trailing: TextButton(
                    onPressed: () => context.go('/appointments'),
                    child: Text(context.tr('reviewChanges')),
                  ),
                ),
              for (var i = 0; i < contacts.length; i++)
                _AttentionTile(
                  delay: Duration(
                    milliseconds: 40 * (missing.length + changes.length + i),
                  ),
                  icon: Icons.mark_unread_chat_alt_outlined,
                  color: AppColors.brand,
                  title:
                      asMap(contacts[i]['parent'])['full_name']?.toString() ??
                      context.tr('roleParent'),
                  subtitle: (contacts[i]['description'] ?? '').toString(),
                  pulse: contacts[i]['priority']?.toString() == 'high',
                  trailing: StatusChip(
                    contacts[i]['priority']?.toString() ?? 'normal',
                  ),
                  onTap: () => context.go('/contacts'),
                ),
            ],
          ],
        ),
      ),
    );
  }

  void _openMatchingStudent(Map<String, dynamic> missingRow) {
    final id = asMap(missingRow['student'])['id']?.toString();
    for (final row in weekRows) {
      if (asMap(row['student'])['id']?.toString() == id) {
        onOpenStudent(row);
        return;
      }
    }
  }
}

class _AttentionTile extends StatelessWidget {
  const _AttentionTile({
    required this.icon,
    required this.color,
    required this.title,
    required this.subtitle,
    this.trailing,
    this.onTap,
    this.pulse = false,
    this.delay = Duration.zero,
  });

  final IconData icon;
  final Color color;
  final String title;
  final String subtitle;
  final Widget? trailing;
  final VoidCallback? onTap;
  final bool pulse;
  final Duration delay;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return FadeSlideIn(
      delay: delay,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 9, horizontal: 4),
          child: Row(
            children: [
              Container(
                width: 38,
                height: 38,
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(icon, size: 19, color: color),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Flexible(
                          child: Text(
                            title,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontWeight: FontWeight.w700,
                              fontSize: 13.5,
                            ),
                          ),
                        ),
                        if (pulse) ...[
                          const SizedBox(width: 8),
                          PulseDot(color: color, size: 5),
                        ],
                      ],
                    ),
                    const SizedBox(height: 2),
                    Text(
                      subtitle,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 11.5,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              if (trailing != null) ...[const SizedBox(width: 8), trailing!],
            ],
          ),
        ),
      ),
    );
  }
}

class _AllClear extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Row(
      children: [
        Container(
          width: 40,
          height: 40,
          decoration: BoxDecoration(
            color: scheme.primary.withValues(alpha: 0.12),
            shape: BoxShape.circle,
          ),
          child: Icon(Icons.check_rounded, color: scheme.primary),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                context.tr('allClear'),
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 2),
              Text(
                context.tr('allClearBody'),
                style: TextStyle(
                  fontSize: 11.5,
                  color: scheme.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _TodayTimeline extends StatelessWidget {
  const _TodayTimeline({required this.appointments, required this.upcoming});

  final List<Map<String, dynamic>> appointments;
  final List<Map<String, dynamic>> upcoming;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionHeader(
              context.tr('todaySchedule'),
              trailing: TextButton(
                onPressed: () => context.go('/appointments'),
                child: Text(context.tr('viewAll')),
              ),
            ),
            if (appointments.isEmpty)
              _EmptySchedule(upcoming: upcoming)
            else
              for (var i = 0; i < appointments.length; i++)
                _TimelineTile(
                  appointment: appointments[i],
                  last: i == appointments.length - 1,
                ),
            if (appointments.isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(
                context.trp('studentsCount', {
                  'count': '${appointments.length}',
                }),
                style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _EmptySchedule extends StatelessWidget {
  const _EmptySchedule({required this.upcoming});
  final List<Map<String, dynamic>> upcoming;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final next = upcoming.isEmpty ? null : upcoming.first;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: scheme.surfaceContainerLow,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Row(
            children: [
              Icon(Icons.event_available_outlined, color: scheme.primary),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      context.tr('noSessionsToday'),
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      context.tr('noSessionsTodayBody'),
                      style: TextStyle(
                        fontSize: 11.5,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        if (next != null) ...[
          const SizedBox(height: 12),
          Text(
            context.tr('nextSession'),
            style: TextStyle(
              fontSize: 10.5,
              fontWeight: FontWeight.w800,
              letterSpacing: 0.6,
              color: scheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(height: 6),
          _CompactAppointment(appointment: next),
        ],
      ],
    );
  }
}

class _TimelineTile extends StatelessWidget {
  const _TimelineTile({required this.appointment, required this.last});

  final Map<String, dynamic> appointment;
  final bool last;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final student = asMap(appointment['student']);
    final status = appointment['status']?.toString();
    final active = status == 'confirmed' || status == 'in_progress';
    final dotColor = active ? scheme.primary : scheme.outline;
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 52,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  formatTime(appointment['starts_at']?.toString()),
                  style: const TextStyle(
                    fontWeight: FontWeight.w800,
                    fontSize: 13,
                  ),
                ),
                Text(
                  formatTime(appointment['ends_at']?.toString()),
                  style: TextStyle(
                    fontSize: 10.5,
                    color: scheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          Column(
            children: [
              Container(
                width: 12,
                height: 12,
                margin: const EdgeInsets.only(top: 3),
                decoration: BoxDecoration(
                  color: dotColor,
                  shape: BoxShape.circle,
                  border: Border.all(color: scheme.surface, width: 2),
                  boxShadow: [
                    BoxShadow(
                      color: dotColor.withValues(alpha: 0.4),
                      blurRadius: 6,
                    ),
                  ],
                ),
              ),
              if (!last)
                Expanded(
                  child: Container(
                    width: 2,
                    color: scheme.outlineVariant.withValues(alpha: 0.6),
                  ),
                ),
            ],
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Padding(
              padding: EdgeInsets.only(bottom: last ? 0 : 14),
              child: Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: scheme.surfaceContainerLow,
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Row(
                  children: [
                    AvatarCircle(
                      name: student['full_name']?.toString(),
                      size: 34,
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            student['full_name']?.toString() ??
                                context.tr('studentFallback'),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontWeight: FontWeight.w700,
                              fontSize: 13,
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            '${asInt(appointment['duration_minutes'])} ${context.tr('minutesUnit')}'
                            '${(appointment['source'] ?? '').toString().isNotEmpty ? ' · ${appointment['source']}' : ''}',
                            style: TextStyle(
                              fontSize: 10.5,
                              color: scheme.onSurfaceVariant,
                            ),
                          ),
                        ],
                      ),
                    ),
                    StatusChip(status),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _WeeklyComplianceCard extends StatelessWidget {
  const _WeeklyComplianceCard({
    required this.days,
    required this.rows,
    required this.totals,
    required this.daily,
  });

  final List<String> days;
  final List<Map<String, dynamic>> rows;
  final Map<String, dynamic> totals;
  final List<_DayTally> daily;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final start = days.isEmpty ? '' : days.first;
    final end = days.isEmpty ? '' : days.last;
    final range = start.isEmpty
        ? ''
        : '${formatDate(start, pattern: 'MMM d')} – ${formatDate(end, pattern: 'MMM d')}';
    final study = asInt(totals['study_minutes']);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionHeader(
              context.tr('weeklyCompliance'),
              trailing: Text(
                context.trp('weekOf', {'range': range}),
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
            if (daily.isEmpty || rows.isEmpty)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 18),
                child: Text(
                  context.tr('noWeeklyData'),
                  style: TextStyle(color: scheme.onSurfaceVariant),
                ),
              )
            else ...[
              SizedBox(
                height: 196,
                child: _WeeklyBarChart(
                  days: days,
                  daily: daily,
                  students: rows.length,
                ),
              ),
              const SizedBox(height: 14),
              Wrap(
                spacing: 14,
                runSpacing: 8,
                children: [
                  _Legend(
                    color: scheme.primary,
                    label: context.tr('complianceSubmitted'),
                  ),
                  _Legend(
                    color: scheme.error,
                    label: context.tr('complianceMissing'),
                  ),
                  _Legend(
                    color: scheme.outline,
                    label: context.tr('complianceUpcoming'),
                  ),
                ],
              ),
            ],
            const Divider(height: 26),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                _TotalChip(
                  icon: Icons.timer_outlined,
                  label: context.tr('studyThisWeek'),
                  value: _durationLabel(context, study),
                ),
                _TotalChip(
                  icon: Icons.fact_check_outlined,
                  label: context.tr('complianceRate'),
                  value:
                      '${asInt(totals['submitted_count'])}/${asInt(totals['expected_count'])}',
                ),
                _TotalChip(
                  icon: Icons.quiz_outlined,
                  label: context.tr('multipleChoice'),
                  value: '${asInt(totals['multiple_choice_count'])}',
                ),
                _TotalChip(
                  icon: Icons.edit_note_rounded,
                  label: context.tr('descriptive'),
                  value: '${asInt(totals['descriptive_count'])}',
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _WeeklyBarChart extends StatelessWidget {
  const _WeeklyBarChart({
    required this.days,
    required this.daily,
    required this.students,
  });

  final List<String> days;
  final List<_DayTally> daily;
  final int students;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final maxY = (students <= 0 ? 1 : students).toDouble();
    final reduce = MediaQuery.disableAnimationsOf(context);

    Widget chart(double t) {
      return BarChart(
        duration: Duration.zero,
        BarChartData(
          maxY: maxY,
          minY: 0,
          alignment: BarChartAlignment.spaceAround,
          gridData: FlGridData(
            show: true,
            drawVerticalLine: false,
            horizontalInterval: maxY <= 5 ? 1 : null,
            getDrawingHorizontalLine: (value) => FlLine(
              color: scheme.outlineVariant.withValues(alpha: 0.45),
              strokeWidth: 1,
              dashArray: const [4, 4],
            ),
          ),
          borderData: FlBorderData(show: false),
          titlesData: FlTitlesData(
            topTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            rightTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            leftTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 26,
                interval: maxY <= 5 ? 1 : null,
                getTitlesWidget: (value, meta) {
                  if (value != value.roundToDouble()) {
                    return const SizedBox.shrink();
                  }
                  return SideTitleWidget(
                    meta: meta,
                    space: 6,
                    child: Text(
                      value.toInt().toString(),
                      style: TextStyle(
                        fontSize: 9.5,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  );
                },
              ),
            ),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 26,
                getTitlesWidget: (value, meta) {
                  final index = value.toInt();
                  if (index < 0 || index >= days.length) {
                    return const SizedBox.shrink();
                  }
                  final date = DateTime.tryParse(days[index]);
                  final label = date == null
                      ? ''
                      : DateFormat('E').format(date);
                  return SideTitleWidget(
                    meta: meta,
                    space: 8,
                    child: Text(
                      label,
                      style: TextStyle(
                        fontSize: 9.5,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  );
                },
              ),
            ),
          ),
          barTouchData: BarTouchData(
            touchTooltipData: BarTouchTooltipData(
              getTooltipColor: (_) => scheme.inverseSurface,
              getTooltipItem: (group, groupIndex, rod, rodIndex) {
                final tally = daily[group.x];
                return BarTooltipItem(
                  [
                    '${context.tr('complianceSubmitted')}: ${tally.submitted}',
                    '${context.tr('complianceMissing')}: ${tally.missing}',
                    '${context.tr('complianceUpcoming')}: ${tally.upcoming}',
                  ].join('\n'),
                  TextStyle(
                    color: scheme.onInverseSurface,
                    fontSize: 11,
                    height: 1.4,
                  ),
                );
              },
            ),
          ),
          barGroups: [
            for (var i = 0; i < daily.length; i++)
              BarChartGroupData(
                x: i,
                barRods: [
                  BarChartRodData(
                    toY: daily[i].total == 0 ? 0.001 : daily[i].total * t,
                    width: 16,
                    borderRadius: BorderRadius.circular(6),
                    color: Colors.transparent,
                    rodStackItems: _stacks(
                      submitted: daily[i].submitted * t,
                      missing: daily[i].missing * t,
                      upcoming: daily[i].upcoming * t,
                      scheme: scheme,
                    ),
                  ),
                ],
              ),
          ],
        ),
      );
    }

    if (reduce) return chart(1);
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0, end: 1),
      duration: const Duration(milliseconds: 950),
      curve: Curves.easeOutCubic,
      builder: (context, value, _) => chart(value),
    );
  }

  List<BarChartRodStackItem> _stacks({
    required double submitted,
    required double missing,
    required double upcoming,
    required ColorScheme scheme,
  }) {
    final items = <BarChartRodStackItem>[];
    var cursor = 0.0;
    if (submitted > 0) {
      items.add(
        BarChartRodStackItem(cursor, cursor + submitted, scheme.primary),
      );
      cursor += submitted;
    }
    if (missing > 0) {
      items.add(BarChartRodStackItem(cursor, cursor + missing, scheme.error));
      cursor += missing;
    }
    if (upcoming > 0) {
      items.add(
        BarChartRodStackItem(
          cursor,
          cursor + upcoming,
          scheme.outline.withValues(alpha: 0.55),
        ),
      );
    }
    return items;
  }
}

class _Legend extends StatelessWidget {
  const _Legend({required this.color, required this.label});
  final Color color;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 9,
          height: 9,
          decoration: BoxDecoration(
            color: color,
            borderRadius: BorderRadius.circular(3),
          ),
        ),
        const SizedBox(width: 6),
        Text(
          label,
          style: TextStyle(
            fontSize: 11,
            color: Theme.of(context).colorScheme.onSurfaceVariant,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    );
  }
}

class _TotalChip extends StatelessWidget {
  const _TotalChip({
    required this.icon,
    required this.label,
    required this.value,
  });
  final IconData icon;
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(13),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 16, color: scheme.primary),
          const SizedBox(width: 8),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                value,
                style: const TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w800,
                ),
              ),
              Text(
                label,
                style: TextStyle(fontSize: 9.5, color: scheme.onSurfaceVariant),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _StudentMatrix extends StatelessWidget {
  const _StudentMatrix({
    required this.rows,
    required this.reportStatus,
    required this.filter,
    required this.onFilter,
    required this.onOpen,
    required this.trend,
  });

  final List<Map<String, dynamic>> rows;
  final List<Map<String, dynamic>> reportStatus;
  final String filter;
  final ValueChanged<String> onFilter;
  final void Function(Map<String, dynamic>) onOpen;
  final List<double> trend;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final visibleIds = reportStatus
        .map((row) => asMap(row['student'])['id']?.toString())
        .toSet();
    final filtered = filter == 'all'
        ? rows
        : rows
              .where(
                (row) => visibleIds.contains(
                  asMap(row['student'])['id']?.toString(),
                ),
              )
              .toList();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionHeader(
              context.tr('weeklyMatrix'),
              trailing: TrendArrow(trend: trend),
            ),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final value in const ['all', 'missing', 'submitted'])
                  ChoiceChip(
                    label: Text(
                      context.tr(
                        value == 'all'
                            ? 'all'
                            : value == 'missing'
                            ? 'missing'
                            : 'submitted',
                      ),
                    ),
                    selected: filter == value,
                    onSelected: (_) => onFilter(value),
                  ),
              ],
            ),
            const SizedBox(height: 10),
            if (filtered.isEmpty)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 18),
                child: Text(
                  context.tr('noData'),
                  style: TextStyle(color: scheme.onSurfaceVariant),
                ),
              )
            else
              for (var i = 0; i < filtered.length; i++)
                _StudentMatrixRow(
                  row: filtered[i],
                  reports: reportStatus,
                  delay: Duration(milliseconds: 50 * i),
                  onTap: () => onOpen(filtered[i]),
                ),
          ],
        ),
      ),
    );
  }
}

class _StudentMatrixRow extends StatelessWidget {
  const _StudentMatrixRow({
    required this.row,
    required this.reports,
    required this.delay,
    required this.onTap,
  });

  final Map<String, dynamic> row;
  final List<Map<String, dynamic>> reports;
  final Duration delay;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final student = asMap(row['student']);
    final days = asListOfMaps(row['days']);
    final summary = asMap(row['summary']);
    final submitted = asInt(summary['submitted_count']);
    final expected = asInt(summary['expected_count']);
    final compliance = expected == 0 ? 0.0 : submitted / expected;
    final today = reports.firstWhere(
      (r) => asMap(r['student'])['id']?.toString() == student['id']?.toString(),
      orElse: () => const <String, dynamic>{},
    );
    return FadeSlideIn(
      delay: delay,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 9, horizontal: 4),
          child: Row(
            children: [
              AvatarCircle(name: student['full_name']?.toString(), size: 38),
              const SizedBox(width: 10),
              Expanded(
                flex: 5,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      student['full_name']?.toString() ??
                          context.tr('studentFallback'),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontWeight: FontWeight.w700,
                        fontSize: 13,
                      ),
                    ),
                    Text(
                      (row['grade_level'] ?? '').toString(),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 10.5,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                flex: 4,
                child: Align(
                  alignment: AlignmentDirectional.centerEnd,
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final day in days)
                          Padding(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 1.5,
                            ),
                            child: _StatusDot(
                              status: day['status']?.toString(),
                              size: 9,
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 10),
              AnimatedProgressRing(
                value: compliance,
                size: 34,
                strokeWidth: 4,
                trackColor: scheme.outlineVariant.withValues(alpha: 0.4),
                child: Text(
                  '${(compliance * 100).round()}',
                  style: const TextStyle(
                    fontSize: 8.5,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              if (today.isNotEmpty) StatusChip(today['status']?.toString()),
            ],
          ),
        ),
      ),
    );
  }
}

class _StatusDot extends StatelessWidget {
  const _StatusDot({required this.status, this.size = 9});
  final String? status;
  final double size;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final color = switch (status) {
      'submitted' => scheme.primary,
      'missing' => scheme.error,
      'upcoming' => scheme.outlineVariant,
      _ => scheme.outlineVariant,
    };
    return Tooltip(
      message: status == null ? '' : statusLabel(context, status),
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          color: color,
          shape: BoxShape.circle,
          border: status == 'upcoming'
              ? Border.all(
                  color: scheme.outline.withValues(alpha: 0.6),
                  width: 1,
                )
              : null,
        ),
      ),
    );
  }
}

class _RecentContacts extends StatelessWidget {
  const _RecentContacts({required this.contacts, required this.onCall});
  final List<Map<String, dynamic>> contacts;
  final Future<void> Function(String?) onCall;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionHeader(
              context.tr('recentContacts'),
              trailing: TextButton(
                onPressed: () => context.go('/contacts'),
                child: Text(context.tr('viewAll')),
              ),
            ),
            if (contacts.isEmpty)
              Text(
                context.tr('noContacts'),
                style: TextStyle(color: scheme.onSurfaceVariant),
              )
            else
              for (var i = 0; i < contacts.take(4).length; i++)
                _ContactRow(
                  contact: contacts[i],
                  delay: Duration(milliseconds: 45 * i),
                  onCall: onCall,
                ),
          ],
        ),
      ),
    );
  }
}

class _ContactRow extends StatelessWidget {
  const _ContactRow({
    required this.contact,
    required this.delay,
    required this.onCall,
  });

  final Map<String, dynamic> contact;
  final Duration delay;
  final Future<void> Function(String?) onCall;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final parent = asMap(contact['parent']);
    final high = contact['priority']?.toString() == 'high';
    return FadeSlideIn(
      delay: delay,
      child: InkWell(
        onTap: () => context.go('/contacts'),
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 7),
          child: Row(
            children: [
              AvatarCircle(name: parent['full_name']?.toString(), size: 34),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Flexible(
                          child: Text(
                            parent['full_name']?.toString() ??
                                context.tr('roleParent'),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontWeight: FontWeight.w600,
                              fontSize: 12.5,
                            ),
                          ),
                        ),
                        if (high) ...[
                          const SizedBox(width: 6),
                          PulseDot(color: scheme.error, size: 5),
                        ],
                      ],
                    ),
                    Text(
                      (contact['description'] ?? '').toString(),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 11,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 6),
              if ((parent['phone'] ?? contact['contact_phone'] ?? '')
                  .toString()
                  .isNotEmpty)
                IconButton(
                  visualDensity: VisualDensity.compact,
                  tooltip: context.tr('callParent'),
                  onPressed: () => onCall(
                    (parent['phone'] ?? contact['contact_phone']).toString(),
                  ),
                  icon: const Icon(Icons.call_outlined, size: 17),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _QuickActionsCard extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionHeader(context.tr('quickActions')),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                OutlinedButton.icon(
                  onPressed: () => context.go('/reports'),
                  icon: const Icon(Icons.menu_book_outlined, size: 17),
                  label: Text(context.tr('reviewReports')),
                ),
                OutlinedButton.icon(
                  onPressed: () => context.go('/contacts'),
                  icon: const Icon(Icons.support_agent_outlined, size: 17),
                  label: Text(context.tr('contacts')),
                ),
                OutlinedButton.icon(
                  onPressed: () => context.go('/appointments'),
                  icon: const Icon(Icons.event_note_outlined, size: 17),
                  label: Text(context.tr('appointments')),
                ),
                OutlinedButton.icon(
                  onPressed: () => context.go('/availability'),
                  icon: const Icon(Icons.calendar_month_outlined, size: 17),
                  label: Text(context.tr('manageAvailability')),
                ),
                OutlinedButton.icon(
                  onPressed: () => context.go('/notifications'),
                  icon: const Icon(Icons.notifications_outlined, size: 17),
                  label: Text(context.tr('notifications')),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _CompactAppointment extends StatelessWidget {
  const _CompactAppointment({required this.appointment});
  final Map<String, dynamic> appointment;

  @override
  Widget build(BuildContext context) {
    final student = asMap(appointment['student']);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          AvatarCircle(name: student['full_name']?.toString(), size: 34),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  student['full_name']?.toString() ??
                      context.tr('studentFallback'),
                  style: const TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                  ),
                ),
                Text(
                  '${formatDate(appointment['starts_at']?.toString())} · ${formatTime(appointment['starts_at']?.toString())}',
                  style: TextStyle(
                    fontSize: 11,
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          StatusChip(appointment['status']?.toString()),
        ],
      ),
    );
  }
}

class _StudentDetailSheet extends StatelessWidget {
  const _StudentDetailSheet({required this.row});
  final Map<String, dynamic> row;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final student = asMap(row['student']);
    final summary = asMap(row['summary']);
    final days = asListOfMaps(row['days']);
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                AvatarCircle(name: student['full_name']?.toString(), size: 48),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        student['full_name']?.toString() ??
                            context.tr('studentFallback'),
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      Text(
                        (row['grade_level'] ?? '').toString(),
                        style: TextStyle(
                          fontSize: 12,
                          color: scheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
                AnimatedProgressRing(
                  value: asInt(summary['expected_count']) == 0
                      ? 0
                      : asInt(summary['submitted_count']) /
                            asInt(summary['expected_count']),
                  size: 54,
                  strokeWidth: 6,
                  trackColor: scheme.outlineVariant.withValues(alpha: 0.4),
                  child: Text(
                    '${asInt(summary['submitted_count'])}/${asInt(summary['expected_count'])}',
                    style: const TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _TotalChip(
                  icon: Icons.timer_outlined,
                  label: context.tr('studyThisWeek'),
                  value: _durationLabel(
                    context,
                    asInt(summary['study_minutes']),
                  ),
                ),
                _TotalChip(
                  icon: Icons.quiz_outlined,
                  label: context.tr('multipleChoice'),
                  value: '${asInt(summary['multiple_choice_count'])}',
                ),
                _TotalChip(
                  icon: Icons.edit_note_rounded,
                  label: context.tr('descriptive'),
                  value: '${asInt(summary['descriptive_count'])}',
                ),
              ],
            ),
            const SizedBox(height: 16),
            Text(
              context.tr('studentProgress'),
              style: const TextStyle(fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: 6),
            for (final day in days)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 5),
                child: Row(
                  children: [
                    SizedBox(
                      width: 76,
                      child: Text(
                        formatDate(
                          day['date']?.toString(),
                          pattern: 'EEE, MMM d',
                        ),
                        style: const TextStyle(fontSize: 12),
                      ),
                    ),
                    _StatusDot(status: day['status']?.toString(), size: 10),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        day['study_minutes'] == null
                            ? ''
                            : '${asInt(day['study_minutes'])} ${context.tr('minutesUnit')}'
                                  ' · ${asInt(day['multiple_choice_count'])} ${context.tr('multipleChoice')}'
                                  ' · ${asInt(day['descriptive_count'])} ${context.tr('descriptive')}',
                        style: TextStyle(
                          fontSize: 11,
                          color: scheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                    StatusChip(day['status']?.toString()),
                  ],
                ),
              ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: () {
                  Navigator.of(context).pop();
                  context.go('/reports');
                },
                icon: const Icon(Icons.menu_book_outlined),
                label: Text(context.tr('reviewReports')),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _DayTally {
  const _DayTally({this.submitted = 0, this.missing = 0, this.upcoming = 0});
  final int submitted;
  final int missing;
  final int upcoming;
  int get total => submitted + missing + upcoming;
}

List<_DayTally> _dailyTotals(List<Map<String, dynamic>> rows, int dayCount) {
  final tallies = List.generate(dayCount, (_) => <String, int>{});
  for (final row in rows) {
    final days = asListOfMaps(row['days']);
    for (var i = 0; i < dayCount && i < days.length; i++) {
      final status = days[i]['status']?.toString() ?? 'upcoming';
      tallies[i][status] = (tallies[i][status] ?? 0) + 1;
    }
  }
  return [
    for (final tally in tallies)
      _DayTally(
        submitted: tally['submitted'] ?? 0,
        missing: tally['missing'] ?? 0,
        upcoming: tally['upcoming'] ?? 0,
      ),
  ];
}

class TrendArrow extends StatelessWidget {
  const TrendArrow({super.key, required this.trend});
  final List<double> trend;

  @override
  Widget build(BuildContext context) {
    if (trend.length < 2) return const SizedBox.shrink();
    final scheme = Theme.of(context).colorScheme;
    final last = trend.last;
    final first = trend.first;
    final rising = last >= first;
    final color = rising ? scheme.primary : scheme.error;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(
          rising ? Icons.trending_up_rounded : Icons.trending_down_rounded,
          size: 16,
          color: color,
        ),
        const SizedBox(width: 4),
        Text(
          rising ? context.tr('trendUp') : context.tr('trendDown'),
          style: TextStyle(
            fontSize: 10.5,
            fontWeight: FontWeight.w700,
            color: color,
          ),
        ),
      ],
    );
  }
}

String _durationLabel(BuildContext context, int minutes) {
  final hours = minutes ~/ 60;
  final rest = minutes % 60;
  if (hours > 0) {
    return context.trp('hoursShort', {'hours': '$hours', 'minutes': '$rest'});
  }
  return context.trp('minutesShort', {'minutes': '$minutes'});
}

List<String> _strings(dynamic value) {
  if (value is List) return value.map((item) => item.toString()).toList();
  return const [];
}
