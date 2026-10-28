# Collection

Planned own-code components: serial collector, record parser/validator, session writer, device-stats reader এবং capture audit। এখন implementation নেই।

Input: versioned RX serial records + [session template](../configs/session.example.json)। Output: [data contract](../docs/DATA_CONTRACT.md) অনুযায়ী নতুন raw session directory। Raw signal অপরিবর্তিত থাকবে; malformed lines-ও diagnostic log-এ থাকবে।

প্রথম milestone reference sensor ছাড়াই unlabeled collection। Fake বা inferred BPM raw label হিসেবে যোগ হবে না।
