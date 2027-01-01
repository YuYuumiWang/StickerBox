using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyTitle("表情匣 · 手机同步助手")]
[assembly: AssemblyDescription("从本机表情匣生成安卓离线同步包")]
[assembly: AssemblyVersion("1.0.0.0")]

internal class PhoneLink
{
    [STAThread]
    static void Main()
    {
        string message = null;
        try
        {
            string here = AppDomain.CurrentDomain.BaseDirectory;
            string root = Path.GetFullPath(Path.Combine(here, "..", "表情匣"));
            string python = Path.Combine(root, "runtime", "pythonw.exe");
            string script = Path.Combine(root, "android", "desktop", "assistant_gui.py");
            if (!File.Exists(python) || !File.Exists(script))
            {
                message = "找不到电脑版表情匣。请将“表情匣手机版”和“表情匣”两个文件夹放在同一层目录，然后重试。";
            }
            else
            {
                var start = new ProcessStartInfo(python, "-B -X utf8 \"" + script + "\"");
                start.UseShellExecute = false;
                start.WorkingDirectory = root;
                start.CreateNoWindow = true;
                foreach (string k in new string[]{"QT_QPA_PLATFORM_PLUGIN_PATH","QT_QPA_PLATFORM","QT_PLUGIN_PATH","STICKER_BOX_DIR","PYTHONPATH","PYTHONHOME"}) start.EnvironmentVariables.Remove(k);
                Process.Start(start);
            }
        }
        catch (Exception)
        {
            message = "无法启动手机同步助手。请检查文件夹是否完整。";
        }
        if(message != null) MessageBox.Show(message, "手机同步助手", MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }
}
