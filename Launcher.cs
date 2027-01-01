using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("表情匣")]
[assembly: AssemblyDescription("本地 QQ 表情管理与中文搜图")]
[assembly: AssemblyVersion("1.0.0.0")]

class Launcher
{
    [STAThread]
    static void Main()
    {
        string home = AppDomain.CurrentDomain.BaseDirectory;
        try
        {
            var task = new ProcessStartInfo(Path.Combine(home, "runtime", "pythonw.exe"),
                "-B -X utf8 \"" + Path.Combine(home, "app.py") + "\"");
            task.WorkingDirectory = home;
            task.UseShellExecute = false;
            task.CreateNoWindow = true;
            task.EnvironmentVariables.Remove("STICKER_BOX_DIR");
            task.EnvironmentVariables.Remove("QT_PLUGIN_PATH");
            task.EnvironmentVariables.Remove("QML2_IMPORT_PATH");
            task.EnvironmentVariables.Remove("QML_IMPORT_PATH");
            task.EnvironmentVariables.Remove("QT_QPA_PLATFORM_PLUGIN_PATH");
            task.EnvironmentVariables.Remove("QT_QPA_PLATFORM");
            Process.Start(task);
        }
        catch (Exception error)
        {
            MessageBox.Show("请保留软件目录中的 runtime 和 app.py。\n" + error.Message,
                            "表情匣", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
