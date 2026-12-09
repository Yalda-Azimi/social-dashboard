import 'package:edubridge_mobile/core/theme.dart';
import 'package:edubridge_mobile/ui/consultant_dashboard.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';

Map<String, dynamic> _user(String id, String name, String role) => {
  'id': id,
  'full_name': name,
  'email': '$id@demo.edu',
  'role': role,
  'phone': '+98 912 000 0000',
};

Map<String, dynamic> _day(String date, String status) => {
  'date': date,
  'weekday': 0,
  'status': status,
  'report_id': status == 'submitted' ? 'r1' : null,
  'study_minutes': status == 'submitted' ? 75 : null,
  'multiple_choice_count': status == 'submitted' ? 12 : null,
  'descriptive_count': status == 'submitted' ? 3 : null,
  'submitted_at': status == 'submitted' ? '2026-12-07T12:00:00+03:30' : null,
};

void main() {
  setUpAll(() async {
    await initializeDateFormatting();
  });

  testWidgets('consultant dashboard lays out on a narrow phone', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    final student = _user('s1', 'آرمان رضایی', 'student');
    final parent = _user('p1', 'ندا رضایی', 'parent');
    final consultant = _user(
      'c1',
      'Dr. Asef Zare / دکتر آصف زارع',
      'consultant',
    );
    final days = [
      _day('2026-12-06', 'missing'),
      _day('2026-12-07', 'missing'),
      _day('2026-12-08', 'upcoming'),
      _day('2026-12-09', 'upcoming'),
      _day('2026-12-10', 'upcoming'),
      _day('2026-12-11', 'upcoming'),
      _day('2026-12-12', 'upcoming'),
    ];
    final weekRow = {
      'student': student,
      'grade_level': 'پایه دوازدهم',
      'days': days,
      'summary': {
        'study_minutes': 75,
        'multiple_choice_count': 12,
        'descriptive_count': 3,
        'submitted_count': 1,
        'missing_count': 1,
        'expected_count': 2,
        'average_minutes_per_submitted_day': 75,
      },
    };
    final contact = {
      'id': 'ct1',
      'parent': parent,
      'student': student,
      'consultant': consultant,
      'category': 'academic_progress',
      'description': 'می‌خواهم دربارهٔ پیشرفت آرمان صحبت کنم.',
      'contact_phone': '+98 912 000 0000',
      'priority': 'high',
      'status': 'new',
      'created_at': '2026-12-05T20:14:25+03:30',
      'updated_at': '2026-12-05T20:14:25+03:30',
    };
    final appointment = {
      'id': 'a1',
      'consultant': consultant,
      'student': student,
      'starts_at': '2026-12-07T16:00:00+03:30',
      'ends_at': '2026-12-07T16:20:00+03:30',
      'duration_minutes': 20,
      'status': 'confirmed',
      'source': 'manual',
      'created_at': '2026-12-05T20:14:25+03:30',
      'updated_at': '2026-12-05T20:14:25+03:30',
    };

    final data = <String, dynamic>{
      'consultant_name': 'Dr. Asef Zare / دکتر آصف زارع',
      'consultant_title': 'مشاور ارشد تحصیلی',
      'total_students': 1,
      'today_appointments_count': 1,
      'upcoming_appointments_count': 1,
      'pending_change_requests_count': 1,
      'today_submitted_reports': 0,
      'today_missing_reports': 1,
      'new_contact_requests': 1,
      'report_deadline': {
        'report_date': '2026-12-07',
        'deadline_at': '2026-12-07T20:00:00+00:00',
        'timezone': 'Asia/Tehran',
        'is_open': true,
      },
      'today_appointments': [appointment],
      'upcoming_appointments': [appointment],
      'pending_appointment_changes': [
        {
          'id': 'cr1',
          'appointment_id': 'a1',
          'requested_by': 'p1',
          'requested_by_name': 'ندا رضایی',
          'status': 'pending',
          'previous_status': 'confirmed',
          'preferred_starts_at': '2026-12-08T17:00:00+03:30',
          'student_note': 'زمان دیگری بهتر است.',
          'consultant_note': null,
          'created_at': '2026-12-05T20:14:25+03:30',
          'resolved_at': null,
          'new_appointment_id': null,
          'appointment': appointment,
        },
      ],
      'report_status': [
        {
          'student': student,
          'grade_level': 'پایه دوازدهم',
          'status': 'missing',
          'report_id': null,
          'submitted_at': null,
          'study_minutes': null,
          'multiple_choice_count': null,
          'descriptive_count': null,
        },
      ],
      'missing_reports': [
        {
          'student': student,
          'grade_level': 'پایه دوازدهم',
          'status': 'missing',
          'report_id': null,
          'submitted_at': null,
          'study_minutes': null,
          'multiple_choice_count': null,
          'descriptive_count': null,
        },
      ],
      'recent_contact_requests': [contact],
      'new_contact_request_items': [contact],
      'weekly': {
        'week_start': '2026-12-06',
        'week_end': '2026-12-12',
        'timezone': 'Asia/Tehran',
        'week_start_day': 6,
        'days': days.map((d) => d['date']).toList(),
        'rows': [weekRow],
        'totals': {
          'study_minutes': 75,
          'multiple_choice_count': 12,
          'descriptive_count': 3,
          'submitted_count': 1,
          'missing_count': 1,
          'expected_count': 2,
          'average_minutes_per_submitted_day': 75,
        },
      },
    };

    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: buildTheme(Brightness.light),
          locale: const Locale('fa'),
          supportedLocales: const [Locale('en'), Locale('fa')],
          localizationsDelegates: const [
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          home: Scaffold(
            body: SingleChildScrollView(
              child: ConsultantDashboard(data: data, onRefresh: () {}),
            ),
          ),
        ),
      ),
    );

    // Repeating ambient animations never settle, so advance frames manually.
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 1200));
    await tester.pump(const Duration(milliseconds: 1200));

    expect(tester.takeException(), isNull);
    expect(find.textContaining('دکتر آصف زارع'), findsWidgets);
    expect(find.text('برنامهٔ امروز'), findsOneWidget);
    expect(find.text('نیاز به توجه'), findsOneWidget);
  });
}
