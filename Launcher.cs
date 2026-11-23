using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Program {
    [STAThread]
    static void Main() {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string scriptPath = Path.Combine(baseDir, "app.py");

        if (!File.Exists(scriptPath)) {
            MessageBox.Show("ไม่พบไฟล์ app.py ในโฟลเดอร์เดียวกับโปรแกรม", "SoftTrick", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }

        string pyLauncher = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Python\Launcher\pyw.exe");
        if (!File.Exists(pyLauncher)) {
            pyLauncher = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Python\Launcher\py.exe");
        }
        if (!File.Exists(pyLauncher)) {
            pyLauncher = "py";
        }

        ProcessStartInfo psi = new ProcessStartInfo();
        psi.FileName = pyLauncher;
        psi.Arguments = "\"" + scriptPath + "\"";
        psi.WorkingDirectory = baseDir;
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.WindowStyle = ProcessWindowStyle.Hidden;

        try {
            Process.Start(psi);
        } catch (Exception ex) {
            MessageBox.Show("ไม่สามารถเปิดโปรแกรมได้: " + ex.Message, "SoftTrick", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
