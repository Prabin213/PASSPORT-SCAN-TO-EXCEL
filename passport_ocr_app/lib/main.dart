import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';

/// API service base URL (backend FastAPI on port 8000)
const String _baseUrl = 'http://127.0.0.1:8000';

// ============================================================
// Model classes for parsed passport data
// ============================================================

class PassportRecord {
  final String passportNumber;
  final String surname;
  final String givenName;
  final String nationality;
  final String dateOfBirth;
  final String dateOfIssue;
  final String dateOfExpiry;
  final String gender;
  final String placeOfBirth;
  final String placeOfIssue;
  final String personalNumber;
  final String rotation;
  final bool mrzValid;
  final String rawOcrText;

  PassportRecord({
    required this.passportNumber,
    required this.surname,
    required this.givenName,
    required this.nationality,
    required this.dateOfBirth,
    required this.dateOfIssue,
    required this.dateOfExpiry,
    required this.gender,
    required this.placeOfBirth,
    required this.placeOfIssue,
    required this.personalNumber,
    required this.rotation,
    required this.mrzValid,
    required this.rawOcrText,
  });

  factory PassportRecord.fromMap(Map<String, dynamic> map) {
    return PassportRecord(
      passportNumber: map['passport_number'] ?? '',
      surname: map['surname'] ?? '',
      givenName: map['given_name'] ?? '',
      nationality: map['nationality'] ?? '',
      dateOfBirth: map['date_of_birth'] ?? '',
      dateOfIssue: map['date_of_issue'] ?? '',
      dateOfExpiry: map['date_of_expiry'] ?? '',
      gender: map['gender'] ?? '',
      placeOfBirth: map['place_of_birth'] ?? '',
      placeOfIssue: map['place_of_issue'] ?? '',
      personalNumber: map['personal_number'] ?? '',
      rotation: map['rotation'] ?? '',
      mrzValid: map['mrz_valid'] ?? false,
      rawOcrText: map['raw_ocr_text'] ?? '',
    );
  }

  Map<String, dynamic> toMap() {
    return {
      'passport_number': passportNumber,
      'surname': surname,
      'given_name': givenName,
      'nationality': nationality,
      'date_of_birth': dateOfBirth,
      'date_of_issue': dateOfIssue,
      'date_of_expiry': dateOfExpiry,
      'gender': gender,
      'place_of_birth': placeOfBirth,
      'place_of_issue': placeOfIssue,
      'personal_number': personalNumber,
      'mrz_valid': mrzValid,
      'rotation': rotation,
      'raw_ocr_text': rawOcrText,
    };
  }
}

/// API helper functions
// ============================================================

Future<PassportRecord> scanPassport(File imageFile) async {
  final bytes = await imageFile.readAsBytes();

  final uri = Uri.parse('$_baseUrl/scan');
  final request = http.MultipartRequest('POST', uri)
    ..fields['rotate'] = 'false'
    ..files.add(
      http.MultipartFile.fromBytes(
        'file',
        bytes,
        filename: imageFile.path.split('/').last,
      ),
    );

  final streamedResponse = await request.send();
  final response = await http.Response.fromStream(streamedResponse);
  final responseBody = response.body;

  if (response.statusCode == 200) {
    final Map<String, dynamic> json = jsonDecode(responseBody);
    return PassportRecord.fromMap(json);
  } else {
    throw Exception('Scan failed: ${response.statusCode} - $responseBody');
  }
}

Future<List<PassportRecord>> listPassports() async {
  final uri = Uri.parse('$_baseUrl/records');
  final response = await http.get(uri);

  if (response.statusCode == 200) {
    final List<dynamic> jsonList = jsonDecode(response.body);
    return jsonList.map((json) => PassportRecord.fromMap(json)).toList();
  } else {
    throw Exception('List failed: ${response.statusCode}');
  }
}

Future<Uint8List> downloadExcel() async {
  final uri = Uri.parse('$_baseUrl/download');
  final response = await http.get(uri);

  if (response.statusCode == 200) {
    return response.bodyBytes;
  } else {
    throw Exception('Download failed: ${response.statusCode}');
  }
}

// ============================================================
// Main app screens
// ============================================================

void main() {
  runApp(const PassportOcrApp());
}

class PassportOcrApp extends StatelessWidget {
  const PassportOcrApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Passport OCR Scanner',
      theme: ThemeData(
        primarySwatch: Colors.indigo,
        scaffoldBackgroundColor: Colors.grey[100],
        elevatedButtonTheme: ElevatedButtonThemeData(
          style: ElevatedButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
            textStyle: const TextStyle(fontSize: 16),
          ),
        ),
      ),
      home: const DashboardScreen(),
    );
  }
}

/// Dashboard screen - overview of scanned passports
// ============================================================

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  late Future<List<PassportRecord>> _recordsFuture;

  @override
  void initState() {
    super.initState();
    _recordsFuture = listPassports();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Passport OCR Scanner'),
        actions: [
          IconButton(
            icon: const Icon(Icons.download),
            tooltip: 'Download Excel',
            onPressed: _downloadExcel,
          ),
        ],
      ),
      body: FutureBuilder<List<PassportRecord>>(
        future: _recordsFuture,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (!snapshot.hasData || snapshot.data!.isEmpty) {
            return Column(
              children: [
                Expanded(child: _emptyState()),
                _buildFooter(),
              ],
            );
          }
          final records = snapshot.data!;
          return Column(
            children: [
              Expanded(
                child: ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: records.length,
                  itemBuilder: (context, index) {
                    final record = records[index];
                    return _buildRecordCard(context, record, index);
                  },
                ),
              ),
              _buildFooter(),
            ],
          );
        },
      ),
      floatingActionButton: FloatingActionButton(
        onPressed: _openCameraScreen,
        tooltip: 'Scan New Passport',
        child: const Icon(Icons.camera),
      ),
    );
  }

  Widget _emptyState() {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(
            Icons.credit_card,
            size: 80,
            color: Colors.grey[300],
          ),
          const SizedBox(height: 16),
          Text(
            'No scanned passports yet',
            style: TextStyle(
              fontSize: 18,
              color: Colors.grey[600],
            ),
          ),
          const SizedBox(height: 8),
          Text(
            'Use the camera button below to scan a passport and save its data',
            style: TextStyle(
              fontSize: 14,
              color: Colors.grey[500],
            ),
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }

  Widget _buildFooter() {
    return Padding(
      padding: const EdgeInsets.all(16.0),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Text(
            'MADE BY PRABIN CHAUDHARY ',
            style: TextStyle(color: Colors.indigo, fontWeight: FontWeight.bold),
          ),
          const Icon(
            Icons.favorite,
            color: Colors.red,
            size: 16,
          ),
        ],
      ),
    );
  }

  Widget _buildRecordCard(
      BuildContext context, PassportRecord record, int index) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Header with passport number and status
            Row(
              children: [
                Expanded(
                  child: Text(
                    'Passport: ${record.passportNumber.isNotEmpty ? record.passportNumber : '—'}',
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 6,
                    vertical: 2,
                  ),
                  decoration: BoxDecoration(
                    color: record.mrzValid ? Colors.green : Colors.red,
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    record.mrzValid ? 'Valid' : 'Invalid',
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 10,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            _buildFieldRow(
              context,
              icon: Icons.date_range,
              label: 'DOB',
              value: record.dateOfBirth,
            ),
            const SizedBox(height: 4),
            _buildFieldRow(
              context,
              icon: Icons.person,
              label: 'Name',
              value: '${record.givenName.isNotEmpty ? record.givenName : ''} ${record.surname.isNotEmpty ? record.surname : ''}'.trim(),
            ),
            const SizedBox(height: 4),
            _buildFieldRow(
              context,
              icon: Icons.public,
              label: 'Nationality',
              value: record.nationality.isNotEmpty ? record.nationality : '—',
            ),
            const SizedBox(height: 4),
            _buildFieldRow(
              context,
              icon: Icons.wc,
              label: 'Gender',
              value: record.gender.isNotEmpty ? record.gender : '—',
            ),
            const SizedBox(height: 12),
            _buildFieldRow(
              context,
              icon: Icons.event_note,
              label: 'Issue',
              value: record.dateOfIssue.isNotEmpty ? record.dateOfIssue : '—',
            ),
            const SizedBox(height: 4),
            _buildFieldRow(
              context,
              icon: Icons.event_note,
              label: 'Expires',
              value: record.dateOfExpiry.isNotEmpty ? record.dateOfExpiry : '—',
            ),
            const SizedBox(height: 12),
            _buildFieldRow(
              context,
              icon: Icons.location_on,
              label: 'Born',
              value: record.placeOfBirth.isNotEmpty
                  ? record.placeOfBirth
                  : '—',
            ),
            const SizedBox(height: 4),
            _buildFieldRow(
              context,
              icon: Icons.build,
              label: 'Issued By',
              value: record.placeOfIssue.isNotEmpty
                  ? record.placeOfIssue
                  : '—',
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(
                onPressed: () {
                  _showRecordDetails(context, record);
                },
                child: const Text('View Details'),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildFieldRow(
      BuildContext context,
      {required IconData icon,
      required String label,
      required String value}) {
    return Row(
      children: [
        Icon(icon, size: 18, color: Colors.indigo[300]),
        const SizedBox(width: 6),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                label,
                style: TextStyle(
                  fontSize: 11,
                  color: Colors.grey[600],
                ),
              ),
              const SizedBox(height: 2),
              Text(
                value,
                style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  void _showRecordDetails(BuildContext context, PassportRecord record) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.of(context).viewInsets.bottom,
        ),
        child: SingleChildScrollView(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Passport Details',
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
                const SizedBox(height: 16),
                _detailRow('Passport Number', record.passportNumber),
                _detailRow('Full Name',
                    '${record.givenName} ${record.surname}'.trim()),
                _detailRow('Nationality', record.nationality),
                _detailRow('Date of Birth', record.dateOfBirth),
                _detailRow('Date of Issue', record.dateOfIssue),
                _detailRow('Date of Expiry', record.dateOfExpiry),
                _detailRow('Gender', record.gender),
                _detailRow('Place of Birth', record.placeOfBirth),
                _detailRow('Place of Issue', record.placeOfIssue),
                _detailRow('Personal Number', record.personalNumber),
                const Spacer(),
                Align(
                  alignment: Alignment.centerRight,
                  child: TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('Close'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _detailRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            flex: 2,
            child: Text(
              label,
              style: TextStyle(
                color: Colors.grey[600],
                fontSize: 14,
              ),
            ),
          ),
          Expanded(
            flex: 3,
            child: Text(
              value,
              style: const TextStyle(
                fontSize: 14,
              ),
            ),
          ),
        ],
      ),
    );
  }

  void _downloadExcel() async {
    try {
      final bytes = await downloadExcel();
      final tempDir = await getTemporaryDirectory();
      final file = File('${tempDir.path}/passports.xlsx');
      await file.writeAsBytes(bytes);
      if (await file.exists()) {
        if (Platform.isWindows) {
          await Process.start('cmd', ['/c', 'start', '', file.path]);
        }
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text('Excel file downloaded successfully'),
              behavior: SnackBarBehavior.floating,
            ),
          );
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Failed to download Excel: $e'),
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
    }
  }

  void _openCameraScreen() {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const CameraScanScreen()),
    ).then((_) {
      setState(() {
        _recordsFuture = listPassports();
      });
    });
  }
}

/// Camera/Scan screen - capture passport image and send to backend
// ============================================================

class CameraScanScreen extends StatefulWidget {
  const CameraScanScreen({super.key});

  @override
  State<CameraScanScreen> createState() => _CameraScanScreenState();
}

class _CameraScanScreenState extends State<CameraScanScreen> {
  bool _isScanning = false;
  PassportRecord? _record;
  String _errorMessage = '';

  Future<void> _pickImage() async {
    setState(() {
      _isScanning = true;
      _errorMessage = '';
    });

    try {
      final picker = ImagePicker();
      final XFile? picked = await picker.pickImage(
        source: ImageSource.camera,
        maxWidth: 1200,
        maxHeight: 1600,
        imageQuality: 85,
      );

      if (picked != null) {
        final imageFile = File(picked.path);
        final record = await scanPassport(imageFile);

        setState(() {
          _record = record;
          _isScanning = false;
        });

        if (mounted) {
          Navigator.of(context).pop();
        }
      } else {
        setState(() {
          _errorMessage = 'No image selected';
          _isScanning = false;
        });
      }
    } catch (e) {
      setState(() {
        _errorMessage = 'Error scanning passport: $e';
        _isScanning = false;
      });
    }
  }

  Future<void> _saveRecord() async {
    if (_record == null) return;

    try {
      final uri = Uri.parse('$_baseUrl/save');
      final response = await http.post(
        uri,
        body: jsonEncode(_record!.toMap()),
        headers: {'Content-Type': 'application/json'},
      );

      if (response.statusCode == 200 || response.statusCode == 201) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text('Passport record saved successfully'),
              behavior: SnackBarBehavior.floating,
            ),
          );
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Text('Failed to save record: ${response.body}'),
              behavior: SnackBarBehavior.floating,
            ),
          );
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Error saving record: $e'),
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Passport Scan'),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          tooltip: 'Back to Dashboard',
          onPressed: () => Navigator.pop(context),
        ),
      ),
      body: _buildBody(),
    );
  }

  Widget _buildBody() {
    if (_isScanning) {
      return const Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            CircularProgressIndicator(),
            SizedBox(height: 16),
            Text('Scanning passport...'),
          ],
        ),
      );
    }

    if (_errorMessage.isNotEmpty) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              Icons.error_outline,
              size: 64,
              color: Colors.red[300],
            ),
            const SizedBox(height: 16),
            Text(
              _errorMessage,
              style: const TextStyle(fontSize: 16, color: Colors.red),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 24),
            ElevatedButton(
              onPressed: _pickImage,
              child: const Text('Try Again'),
            ),
          ],
        ),
      );
    }

    if (_record != null) {
      return _buildScanResultScreen();
    }

    return _buildCameraPreview();
  }

  Widget _buildCameraPreview() {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Container(
            width: 200,
            height: 250,
            decoration: BoxDecoration(
              color: Colors.grey[200],
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: Colors.grey[300]!, width: 2),
            ),
            child: Center(
              child: Icon(
                Icons.camera_alt,
                size: 80,
                color: Colors.grey[400],
              ),
            ),
          ),
          const SizedBox(height: 32),
          Text(
            'Tap to capture passport image',
            style: TextStyle(
              fontSize: 18,
              color: Colors.grey[700],
            ),
          ),
          const SizedBox(height: 16),
          ElevatedButton.icon(
            onPressed: _pickImage,
            icon: const Icon(Icons.camera),
            label: const Text('Capture Passport'),
            style: ElevatedButton.styleFrom(
              padding:
                  const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
              textStyle: const TextStyle(fontSize: 16),
            ),
          ),
          const SizedBox(height: 16),
          Text(
            'Passport should be well-lit and placed clearly in view',
            style: TextStyle(
              fontSize: 12,
              color: Colors.grey[500],
            ),
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }

  Widget _buildScanResultScreen() {
    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Icon(
                    Icons.credit_card,
                    color: Colors.indigo,
                    size: 24,
                  ),
                  const SizedBox(width: 8),
                  Text(
                    'Passport: ${_record!.passportNumber.isNotEmpty ? _record!.passportNumber : '—'}',
                    style: const TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ],
              ),
              const Divider(height: 32),
              Row(
                children: [
                  Icon(
                    _record!.mrzValid ? Icons.check_circle : Icons.error,
                    color: _record!.mrzValid ? Colors.green : Colors.red,
                    size: 20,
                  ),
                  const SizedBox(width: 8),
                  Text(
                    _record!.mrzValid ? 'MRZ Valid' : 'MRZ Invalid',
                    style: TextStyle(
                      color: _record!.mrzValid ? Colors.green : Colors.red,
                      fontSize: 14,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ],
              ),
              const Divider(height: 24),
              _buildScanField(
                icon: Icons.date_range,
                label: 'DOB',
                value: _record!.dateOfBirth,
              ),
              const SizedBox(height: 8),
              _buildScanField(
                icon: Icons.person,
                label: 'Full Name',
                value: '${_record!.givenName} ${_record!.surname}'.trim(),
              ),
              const SizedBox(height: 8),
              _buildScanField(
                icon: Icons.public,
                label: 'Nationality',
                value: _record!.nationality,
              ),
              const SizedBox(height: 8),
              _buildScanField(
                icon: Icons.wc,
                label: 'Gender',
                value: _record!.gender,
              ),
              const SizedBox(height: 8),
              _buildScanField(
                icon: Icons.event_note,
                label: 'Date of Issue',
                value: _record!.dateOfIssue,
              ),
              const SizedBox(height: 8),
              _buildScanField(
                icon: Icons.event_note,
                label: 'Date of Expiry',
                value: _record!.dateOfExpiry,
              ),
              const SizedBox(height: 8),
              _buildScanField(
                icon: Icons.location_on,
                label: 'Place of Birth',
                value: _record!.placeOfBirth,
              ),
              const SizedBox(height: 8),
              _buildScanField(
                icon: Icons.build,
                label: 'Place of Issue',
                value: _record!.placeOfIssue,
              ),
              const SizedBox(height: 8),
              _buildScanField(
                icon: Icons.insert_drive_file,
                label: 'Personal Number',
                value: _record!.personalNumber,
              ),
              const Divider(height: 24),
              Row(
                children: [
                  Expanded(
                    child: ElevatedButton.icon(
                      onPressed: _saveRecord,
                      icon: const Icon(Icons.save),
                      label: const Text('Save to Excel'),
                      style: ElevatedButton.styleFrom(
                        padding:
                            const EdgeInsets.symmetric(vertical: 12),
                        backgroundColor: Colors.indigo,
                        foregroundColor: Colors.white,
                      ),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: OutlinedButton(
                      onPressed: () {
                        if (mounted) {
                          Navigator.pop(context);
                        }
                      },
                      child: const Text('View Records'),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildScanField({
    required IconData icon,
    required String label,
    required String value,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(icon, size: 16, color: Colors.indigo[300]),
            const SizedBox(width: 4),
            Text(
              label,
              style: TextStyle(
                fontSize: 11,
                color: Colors.grey[600],
              ),
            ),
          ],
        ),
        const SizedBox(height: 2),
        Text(
          value.isNotEmpty ? value : '—',
          style: const TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w500,
          ),
        ),
      ],
    );
  }
}
