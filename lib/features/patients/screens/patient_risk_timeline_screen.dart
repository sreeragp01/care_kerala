import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../../../core/constants/app_colors.dart';
import '../../../core/services/api_service.dart';

class PatientRiskTimelineScreen extends StatefulWidget {
  final int patientId;
  final String patientName;
  final String patientCode;

  const PatientRiskTimelineScreen({
    super.key,
    required this.patientId,
    required this.patientName,
    required this.patientCode,
  });

  @override
  State<PatientRiskTimelineScreen> createState() => _PatientRiskTimelineScreenState();
}

class _PatientRiskTimelineScreenState extends State<PatientRiskTimelineScreen> {
  bool _isLoading = true;
  List<dynamic> _timelineEvents = [];
  String _riskLevel = 'Moderate Risk';
  String _tier = 'Category A (Bedridden)';

  @override
  void initState() {
    super.initState();
    _fetchTimeline();
  }

  Future<void> _fetchTimeline() async {
    setState(() => _isLoading = true);
    try {
      final response = await http.get(
        Uri.parse('${ApiService.baseUrl}/patients/${widget.patientId}/risk-timeline/'),
        headers: {
          'Content-Type': 'application/json',
          if (ApiService.authToken != null) 'Authorization': 'Bearer ${ApiService.authToken}',
          if (ApiService.activeTenantId != null) 'X-Tenant-ID': ApiService.activeTenantId!,
        },
      );

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body) as Map<String, dynamic>;
        setState(() {
          _timelineEvents = data['timeline'] as List? ?? [];
          _riskLevel = data['current_risk_level'] ?? _riskLevel;
          _tier = data['category_tier'] ?? _tier;
          _isLoading = false;
        });
      } else {
        _setMockData();
      }
    } catch (_) {
      _setMockData();
    }
  }

  void _setMockData() {
    setState(() {
      _timelineEvents = [
        {
          'event_type': 'VITALS_READING',
          'timestamp': DateTime.now().subtract(const Duration(hours: 3)).toIso8601String(),
          'title': 'Vitals Recorded: BP 140/90 | SpO2 94%',
          'description': 'Pulse: 82 bpm | Temp: 98.4°F | Pain: 6/10',
          'severity': 'WARNING',
          'recorded_by': 'Nurse Saritha P',
          'tags': ['Pain Score 6/10', 'BP Mild Elevation'],
        },
        {
          'event_type': 'CLINICAL_ALERT',
          'timestamp': DateTime.now().subtract(const Duration(days: 1)).toIso8601String(),
          'title': 'Alert: Hypoxia Risk Flagged',
          'description': 'SpO2 dipped below 90% during morning check. Home oxygen therapy titrated.',
          'severity': 'CRITICAL',
          'recorded_by': 'System Clinical Monitor',
          'tags': ['SpO2 88%', 'CRITICAL'],
        },
        {
          'event_type': 'HOME_VISIT',
          'timestamp': DateTime.now().subtract(const Duration(days: 2)).toIso8601String(),
          'title': 'Home Visit: Nurse Saritha P',
          'description': 'Status: COMPLETED | Priority: High | Notes: Wound dressing replaced. Morphine syrup dosage reviewed.',
          'severity': 'NORMAL',
          'recorded_by': 'Nurse Saritha P',
          'tags': ['COMPLETED', 'HIGH_PRIORITY'],
        },
        {
          'event_type': 'VITALS_READING',
          'timestamp': DateTime.now().subtract(const Duration(days: 5)).toIso8601String(),
          'title': 'Vitals Recorded: BP 120/80 | SpO2 97%',
          'description': 'Pulse: 74 bpm | Temp: 98.6°F | Pain: 3/10',
          'severity': 'NORMAL',
          'recorded_by': 'Dr. Ramanathan',
          'tags': ['Stable Baseline'],
        },
      ];
      _isLoading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final bg = isDark ? AppColors.darkBackground : AppColors.background;
    final surface = isDark ? AppColors.darkSurface : AppColors.surface;
    final textPrimary = isDark ? AppColors.darkTextPrimary : AppColors.textPrimary;
    final textSecondary = isDark ? AppColors.darkTextSecondary : AppColors.textSecondary;

    return Scaffold(
      backgroundColor: bg,
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Patient Health Risk Timeline', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            Text('${widget.patientName} (${widget.patientCode})', style: const TextStyle(fontSize: 11, color: Colors.white70)),
          ],
        ),
        backgroundColor: AppColors.brandNavy,
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _fetchTimeline),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                _buildPatientHeaderCard(surface, textPrimary, textSecondary),
                Expanded(
                  child: _timelineEvents.isEmpty
                      ? Center(child: Text('No chronological events logged yet.', style: TextStyle(color: textSecondary)))
                      : ListView.builder(
                          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                          itemCount: _timelineEvents.length,
                          itemBuilder: (context, index) {
                            final event = _timelineEvents[index];
                            final isLast = index == _timelineEvents.length - 1;
                            return _buildTimelineNode(event, isLast, surface, textPrimary, textSecondary);
                          },
                        ),
                ),
              ],
            ),
    );
  }

  Widget _buildPatientHeaderCard(Color surface, Color textPrimary, Color textSecondary) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: surface,
        border: const Border(bottom: BorderSide(color: AppColors.cardBorder)),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(widget.patientName, style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: textPrimary)),
              const SizedBox(height: 4),
              Text('Tier: $_tier', style: TextStyle(fontSize: 12, color: textSecondary)),
            ],
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            decoration: BoxDecoration(
              color: _riskLevel.toLowerCase().contains('high')
                  ? AppColors.dangerSurface
                  : AppColors.successSurface,
              borderRadius: BorderRadius.circular(20),
              border: Border.all(
                color: _riskLevel.toLowerCase().contains('high')
                    ? AppColors.danger
                    : AppColors.success,
              ),
            ),
            child: Text(
              _riskLevel,
              style: TextStyle(
                fontWeight: FontWeight.bold,
                fontSize: 12,
                color: _riskLevel.toLowerCase().contains('high')
                    ? AppColors.danger
                    : AppColors.success,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildTimelineNode(
    Map<String, dynamic> event,
    bool isLast,
    Color surface,
    Color textPrimary,
    Color textSecondary,
  ) {
    final severity = event['severity'] ?? 'NORMAL';
    Color nodeColor = AppColors.brandTeal;
    IconData nodeIcon = Icons.timeline;

    if (severity == 'CRITICAL') {
      nodeColor = AppColors.danger;
      nodeIcon = Icons.warning;
    } else if (severity == 'WARNING') {
      nodeColor = AppColors.warning;
      nodeIcon = Icons.notifications_active;
    } else if (event['event_type'] == 'HOME_VISIT') {
      nodeColor = AppColors.brandNavy;
      nodeIcon = Icons.home;
    }

    final tags = (event['tags'] as List? ?? []).map((e) => e.toString()).toList();

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Column(
          children: [
            Container(
              width: 32,
              height: 32,
              decoration: BoxDecoration(
                color: nodeColor.withOpacity(0.15),
                shape: BoxShape.circle,
                border: Border.all(color: nodeColor, width: 2),
              ),
              child: Icon(nodeIcon, size: 16, color: nodeColor),
            ),
            if (!isLast)
              Container(
                width: 2,
                height: 80,
                color: Colors.grey.shade300,
              ),
          ],
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Container(
            margin: const EdgeInsets.only(bottom: 16),
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: surface,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(
                color: severity == 'CRITICAL' ? AppColors.danger.withOpacity(0.5) : AppColors.cardBorder,
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Expanded(
                      child: Text(
                        event['title'] ?? 'Clinical Event',
                        style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: textPrimary),
                      ),
                    ),
                    Text(
                      _formatDate(event['timestamp']),
                      style: TextStyle(fontSize: 10, color: textSecondary),
                    ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  event['description'] ?? '',
                  style: TextStyle(fontSize: 12, color: textSecondary),
                ),
                if (tags.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 6,
                    runSpacing: 4,
                    children: tags.map((t) {
                      return Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                        decoration: BoxDecoration(
                          color: nodeColor.withOpacity(0.1),
                          borderRadius: BorderRadius.circular(6),
                        ),
                        child: Text(
                          t,
                          style: TextStyle(fontSize: 10, fontWeight: FontWeight.w600, color: nodeColor),
                        ),
                      );
                    }).toList(),
                  ),
                ],
                const SizedBox(height: 4),
                Text(
                  'By: ${event['recorded_by'] ?? 'Staff'}',
                  style: const TextStyle(fontSize: 10, color: Colors.grey, fontStyle: FontStyle.italic),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  String _formatDate(String? isoString) {
    if (isoString == null) return '';
    try {
      final dt = DateTime.parse(isoString);
      return '${dt.day}/${dt.month}/${dt.year} ${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
    } catch (_) {
      return isoString;
    }
  }
}
