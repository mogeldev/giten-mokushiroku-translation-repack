// Patching, staging and emulator start - shared by the window and the --selftest mode.
// No game data ships with this program.
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;

namespace GitenLauncher;

sealed class Lang
{
    public string Dir { get; set; }
    public string Code { get; set; }
    public string Name { get; set; }
    public override string ToString() => Name;   // shown by the styled combo box
}

sealed class Settings
{
    public string Language { get; set; }
    public string Hd { get; set; }
    public string Fd { get; set; }
    public bool Verbose { get; set; }
    public bool Fullscreen { get; set; }
    public bool Aspect { get; set; } = true;
    public string Shader { get; set; } = "sharp";
    public string Music { get; set; } = "midi";
}

/// <summary>Music choice.  FM is done on the staged floppy (MIDI driver removed from CONFIG.SYS),
/// the rest are DOSBox-X -set overrides.</summary>
static class Audio
{
    public static readonly (string Label, string Music)[] Choices =
    {
        ("MIDI (best)", "midi"),
        ("FM synth (PC-98)", "fm"),
        ("Off", "off"),
    };

    public static string Args(Settings s) => s.Music == "off"
        ? " -set \"mixer nosound=true\" -set \"midi mididevice=none\""
        : "";
}

/// <summary>DOSBox-X video options, passed as -set overrides (the conf stays untouched).</summary>
static class Video
{
    // label shown in the launcher -> glshader value
    public static readonly (string Label, string Shader)[] Filters =
    {
        ("Sharp pixels", "sharp"),
        ("Smooth", "none"),
        ("Scanlines", "scan2x"),
        ("CRT / TV", "tv2x"),
    };

    /// <param name="workW">usable screen width in physical pixels (taskbar excluded)</param>
    /// <param name="workH">usable screen height in physical pixels</param>
    public static string Args(Settings s, double workW, double workH)
    {
        // window: as large as fits ~85% of the screen height, in the picture's shape (4:3 or 16:10)
        double ratio = s.Aspect ? 4.0 / 3 : 1.6;
        int h = (int)Math.Min(workH * 0.85, workW * 0.95 / ratio);
        int w = (int)(h * ratio);
        return $" -set \"render glshader={s.Shader}\" -set \"render aspect={(s.Aspect ? "true" : "false")}\"" +
               $" -set \"sdl windowresolution={w}x{h}\" -set \"sdl fullresolution=desktop\"" +
               (s.Fullscreen ? " -fullscreen" : "");
    }
}

/// <summary>One line of patcher output, classified.</summary>
sealed class PatchEvent
{
    public string Kind;      // "log" | "step" | "progress" | "done"
    public string Text;
    public int Step, Steps, Percent;
    public double Seconds;

    public static PatchEvent Parse(string line)
    {
        if (!line.StartsWith("@@")) return new PatchEvent { Kind = "log", Text = line };
        var parts = line.Substring(2).Split(' ', 4);
        try
        {
            switch (parts[0])
            {
                case "step":
                    return new PatchEvent { Kind = "step", Step = int.Parse(parts[1]), Steps = int.Parse(parts[2]),
                                            Text = parts.Length > 3 ? parts[3] : "" };
                case "progress":
                    return new PatchEvent { Kind = "progress", Percent = int.Parse(parts[1]) };
                case "done":
                    return new PatchEvent { Kind = "done", Seconds = double.Parse(parts[1], System.Globalization.CultureInfo.InvariantCulture) };
            }
        }
        catch (FormatException) { }
        return new PatchEvent { Kind = "log", Text = line };
    }
}

static class Bundle
{
    static string Python(string root) =>
        File.Exists(Path.Combine(root, "python", "python.exe")) ? Path.Combine(root, "python", "python.exe") : "python";

    /// <summary>Runs the patcher; every output line goes to <paramref name="onEvent"/>.
    /// Returns true when the patched image exists.</summary>
    public static bool Patch(string root, string langDir, string hd, string outImage, Action<PatchEvent> onEvent,
                             string fd = null, string outFd = null, bool verbose = false)
    {
        void Log(string s) => onEvent(new PatchEvent { Kind = "log", Text = s });
        var python = Python(root);
        var patcher = Path.Combine(root, "tools", "patcher.py");
        if (!File.Exists(patcher)) { Log("tools/patcher.py is missing from the package"); return false; }
        var args = $"-I -X utf8 -u \"{patcher}\" --hd \"{hd}\" --lang \"{langDir}\" --out \"{outImage}\"";
        if (!string.IsNullOrEmpty(fd) && !string.IsNullOrEmpty(outFd)) args += $" --fd \"{fd}\" --out-fd \"{outFd}\"";
        if (verbose) args += " --verbose";
        Log("> " + python + " " + args);
        var psi = new ProcessStartInfo(python, args)
        {
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true,
            WorkingDirectory = root,
            StandardOutputEncoding = System.Text.Encoding.UTF8,
            StandardErrorEncoding = System.Text.Encoding.UTF8
        };
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        try
        {
            using var p = Process.Start(psi);
            p.OutputDataReceived += (_, e) => { if (e.Data != null) onEvent(PatchEvent.Parse(e.Data)); };
            p.ErrorDataReceived += (_, e) => { if (e.Data != null) Log(e.Data); };
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            p.WaitForExit();
            if (p.ExitCode != 0) Log($"patcher exited with code {p.ExitCode}");
            return p.ExitCode == 0 && File.Exists(outImage);
        }
        catch (Exception e)
        {
            Log("cannot run " + python + ": " + e.Message + "  (is Python 3 installed and on PATH?)");
            return false;
        }
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateHardLinkW(string newName, string existingName, IntPtr sec);

    /// <summary>Puts the two images where DOSBox-X expects them: next to dosbox-x.exe,
    /// under the fixed names the bundled conf mounts.  The big image is hard-linked.</summary>
    public static void PrepareRun(string root, string patchedHd, string fd, bool fmOnly = false)
    {
        var dir = Path.Combine(root, "emulator");
        Directory.CreateDirectory(dir);
        var hdTarget = Path.Combine(dir, "Giten Megami Tensei HD.hdi");
        var fdTarget = Path.Combine(dir, "Giten Megami Tensei Boot FD.fdi");
        if (File.Exists(hdTarget)) File.Delete(hdTarget);
        if (!CreateHardLinkW(hdTarget, patchedHd, IntPtr.Zero))
            File.Copy(patchedHd, hdTarget, true);
        File.Copy(fd, fdTarget, true);
        if (fmOnly)
        {
            // drop MIDE.DRV from CONFIG.SYS on the staged copy -> the game plays FM
            var tool = Path.Combine(root, "tools", "fdconfig.py");
            using var p = Process.Start(new ProcessStartInfo(Python(root),
                $"-I -X utf8 \"{tool}\" apply \"{fd}\" \"{fdTarget}\"")
                { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = root });
            p.WaitForExit();
            if (p.ExitCode != 0) throw new IOException("fdconfig.py failed (FM music)");
        }
    }

    public static string StartDosbox(string root, out Process proc, string extraArgs = "")
    {
        var exe = Path.Combine(root, "emulator", "dosbox-x.exe");
        var conf = Path.Combine(root, "emulator", "dosbox-x.conf");
        proc = null;
        if (!File.Exists(exe)) return "emulator/dosbox-x.exe is missing from the package";
        if (!File.Exists(conf)) return "emulator/dosbox-x.conf is missing from the package";
        try
        {
            proc = Process.Start(new ProcessStartInfo(exe, "-conf \"" + conf + "\"" + extraArgs)
            {
                WorkingDirectory = Path.Combine(root, "emulator"),
                UseShellExecute = false
            });
            return null;
        }
        catch (Exception e)
        {
            return "failed to start DOSBox-X: " + e.Message;
        }
    }

    /// <summary>First "## " heading of CREDITS.md, shown in the window.</summary>
    public static string Credit(string langDir)
    {
        var p = Path.Combine(langDir ?? "", "CREDITS.md");
        if (!File.Exists(p)) return "";
        return File.ReadLines(p).FirstOrDefault(l => l.StartsWith("## "))?.Substring(3).Trim() ?? "";
    }
}

static class SelfTest
{
    /// <summary>Headless check: patch game\ images with translation\en and stage the run.</summary>
    public static int Run()
    {
        var root = AppContext.BaseDirectory.TrimEnd('\\');
        var langDir = Path.Combine(root, "translation", "en");
        var hd = Path.Combine(root, "game", "Giten Megami Tensei HD.hdi");
        var fd = Path.Combine(root, "game", "Giten Megami Tensei Boot FD.fdi");
        var outImage = Path.Combine(root, "out", "selftest.hdi");
        var log = new List<string>();
        int lastStep = 0;
        void On(PatchEvent e)
        {
            if (e.Kind == "step") { lastStep = e.Step; log.Add($"[{e.Step}/{e.Steps}] {e.Text}"); }
            else if (e.Kind == "log") log.Add(e.Text);
        }
        if (!Directory.Exists(langDir)) return Fail("no translation/en", log);
        if (!File.Exists(hd)) return Fail("put your HD image in game\\", log);
        if (!Bundle.Patch(root, langDir, hd, outImage, On)) return Fail("patch", log);
        Bundle.PrepareRun(root, outImage, fd);
        if (!File.Exists(Path.Combine(root, "emulator", "Giten Megami Tensei HD.hdi"))) return Fail("run image", log);
        log.Add($"OK (last step {lastStep})");
        File.WriteAllLines(Path.Combine(root, "selftest.log"), log);
        return 0;
    }

    static int Fail(string why, List<string> log)
    {
        log.Add("FAIL: " + why);
        File.WriteAllLines(Path.Combine(AppContext.BaseDirectory, "selftest.log"), log);
        return 1;
    }
}
