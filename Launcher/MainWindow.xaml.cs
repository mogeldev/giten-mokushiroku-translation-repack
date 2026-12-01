using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Microsoft.Win32;

namespace GitenLauncher;

public partial class MainWindow : Window
{
    readonly string root = AppContext.BaseDirectory.TrimEnd('\\');
    readonly Stopwatch clock = new();
    readonly DispatcherTimer ticker = new() { Interval = TimeSpan.FromMilliseconds(500) };
    string currentStep = "";
    Process running;

    string SettingsPath => Path.Combine(root, "launcher.json");
    string OutFd => Path.Combine(root, "out", "Giten Megami Tensei Boot FD (patched).fdi");

    public MainWindow()
    {
        InitializeComponent();
        ticker.Tick += (_, _) => TimeText.Text = $"{clock.Elapsed:m\\:ss}";
        BuildChips();
        LoadLangs();
        FilterBox.ItemsSource = Video.Filters.Select(f => f.Label).ToList();
        FilterBox.SelectedIndex = 0;
        AspectBox.IsChecked = true;
        MusicBox.ItemsSource = Audio.Choices.Select(c => c.Label).ToList();
        MusicBox.SelectedIndex = 0;
        ApplySettings();
        LangBox.SelectionChanged += (_, _) => { UpdateOutPath(); UpdateCredit(); };
        UpdateOutPath();
        UpdateCredit();
    }

    // ------------------------------------------------------------------ setup
    void LoadLangs()
    {
        var langs = new List<Lang>();
        var dir = Path.Combine(root, "translation");
        if (Directory.Exists(dir))
            foreach (var d in Directory.GetDirectories(dir).OrderBy(x => x))
            {
                var l = new Lang { Dir = d, Code = Path.GetFileName(d), Name = Path.GetFileName(d) };
                var meta = Path.Combine(d, "meta.json");
                if (File.Exists(meta))
                    try
                    {
                        using var doc = JsonDocument.Parse(File.ReadAllText(meta));
                        if (doc.RootElement.TryGetProperty("name", out var n)) l.Name = n.GetString();
                        if (doc.RootElement.TryGetProperty("code", out var c)) l.Code = c.GetString();
                    }
                    catch (JsonException) { }
                langs.Add(l);
            }
        if (langs.Count == 0) langs.Add(new Lang { Dir = "", Code = "orig", Name = "Original (no patch)" });
        LangBox.ItemsSource = langs;
        LangBox.SelectedIndex = 0;
    }

    void ApplySettings()
    {
        var hd = Path.Combine(root, "game", "Giten Megami Tensei HD.hdi");
        var fd = Path.Combine(root, "game", "Giten Megami Tensei Boot FD.fdi");
        if (File.Exists(hd)) HdBox.Text = hd;
        if (File.Exists(fd)) FdBox.Text = fd;
        if (!File.Exists(SettingsPath)) return;
        try
        {
            var s = JsonSerializer.Deserialize<Settings>(File.ReadAllText(SettingsPath));
            if (s == null) return;
            if (File.Exists(s.Hd)) HdBox.Text = s.Hd;
            if (File.Exists(s.Fd)) FdBox.Text = s.Fd;
            VerboseBox.IsChecked = s.Verbose;
            FullscreenBox.IsChecked = s.Fullscreen;
            AspectBox.IsChecked = s.Aspect;
            var f = Array.FindIndex(Video.Filters, x => x.Shader == s.Shader);
            if (f >= 0) FilterBox.SelectedIndex = f;
            var m = Array.FindIndex(Audio.Choices, x => x.Music == s.Music);
            if (m >= 0) MusicBox.SelectedIndex = m;
            var match = ((List<Lang>)LangBox.ItemsSource).FindIndex(l => l.Code == s.Language);
            if (match >= 0) LangBox.SelectedIndex = match;
        }
        catch (Exception e) when (e is JsonException or IOException) { }
    }

    Settings Current() => new()
    {
        Language = (LangBox.SelectedItem as Lang)?.Code,
        Hd = HdBox.Text,
        Fd = FdBox.Text,
        Verbose = VerboseBox.IsChecked == true,
        Fullscreen = FullscreenBox.IsChecked == true,
        Aspect = AspectBox.IsChecked == true,
        Shader = Video.Filters[Math.Max(0, FilterBox.SelectedIndex)].Shader,
        Music = Audio.Choices[Math.Max(0, MusicBox.SelectedIndex)].Music
    };

    void SaveSettings()
    {
        var s = Current();
        try { File.WriteAllText(SettingsPath, JsonSerializer.Serialize(s, new JsonSerializerOptions { WriteIndented = true })); }
        catch (IOException) { }
    }

    void UpdateOutPath()
    {
        if (LangBox.SelectedItem is Lang l)
        {
            OutBox.Text = Path.Combine(root, "out", $"Giten Megami Tensei HD ({l.Code}).hdi");
            ImagesPanel.Visibility = Patched(l) ? Visibility.Collapsed : Visibility.Visible;
        }
    }

    // patched image + floppy already built for this language: no source images needed
    bool Patched(Lang l) => l.Dir.Length > 0 && File.Exists(OutBox.Text) && File.Exists(OutFd);

    void UpdateCredit()
    {
        var c = Bundle.Credit((LangBox.SelectedItem as Lang)?.Dir);
        CreditText.Text = c.Length > 0 ? "Translation: " + c : "";
    }

    void Pick(System.Windows.Controls.TextBox box, string filter)
    {
        var d = new OpenFileDialog { Filter = filter };
        if (box.Text.Length > 0 && Directory.Exists(Path.GetDirectoryName(box.Text)))
            d.InitialDirectory = Path.GetDirectoryName(box.Text);
        if (d.ShowDialog(this) == true) box.Text = d.FileName;
    }

    void BrowseHd(object s, RoutedEventArgs e) => Pick(HdBox, "Hard-disk image (*.hdi)|*.hdi|All files|*.*");
    void BrowseFd(object s, RoutedEventArgs e) => Pick(FdBox, "Boot floppy image (*.fdi)|*.fdi|All files|*.*");
    void CopyLog(object s, RoutedEventArgs e) { if (LogBox.Text.Length > 0) Clipboard.SetText(LogBox.Text); }

    // ------------------------------------------------------------------ actions
    void PatchAndPlay(object sender, RoutedEventArgs e)
    {
        var lang = LangBox.SelectedItem as Lang;
        if (lang == null || lang.Dir.Length == 0) { StartGame(OutBox.Text, FdBox.Text); return; }
        if (Patched(lang)) { SaveSettings(); StartGame(OutBox.Text, OutFd); return; }
        if (!File.Exists(HdBox.Text)) { Warn("Select your own hard-disk image (HD.hdi)."); return; }
        if (!File.Exists(FdBox.Text)) { Warn("Select the boot floppy image (FD.fdi)."); return; }
        SaveSettings();

        ResetLog();
        SetBusy(true);
        Bar.Value = 0;
        Bar.IsIndeterminate = false;
        StepText.Text = "Starting ...";
        clock.Restart();
        ticker.Start();
        Append($"Patching {lang.Name}  -  {DateTime.Now:HH:mm:ss}");

        string langDir = lang.Dir, hd = HdBox.Text, fd = FdBox.Text, outImage = OutBox.Text;
        bool verbose = VerboseBox.IsChecked == true;
        Task.Run(() => Bundle.Patch(root, langDir, hd, outImage, ev => Dispatcher.BeginInvoke(() => OnEvent(ev)),
                                    fd, OutFd, verbose))
            .ContinueWith(t => Dispatcher.BeginInvoke(() =>
            {
                ticker.Stop();
                SetBusy(false);
                if (!t.Result)
                {
                    StepText.Text = "Patch failed" + (currentStep.Length > 0 ? " during: " + currentStep : "");
                    Bar.Foreground = (System.Windows.Media.Brush)FindResource("Accent");
                    Append("");
                    Append("PATCH FAILED - the lines above show why. Use \"Copy log\" to report it.");
                    return;
                }
                Bar.Value = 100;
                MarkStep(0, done: true);
                Bar.Foreground = (System.Windows.Media.Brush)FindResource("Ok");
                StepText.Text = $"Done in {clock.Elapsed:m\\:ss}";
                UpdateOutPath();
                StartGame(outImage, OutFd);
            }));
    }

    void OnEvent(PatchEvent ev)
    {
        switch (ev.Kind)
        {
            case "step":
                currentStep = ev.Text;
                StepText.Text = $"Step {ev.Step} of {ev.Steps}:  {ev.Text}";
                MarkStep(ev.Step);
                Append("");
                Append($"[{ev.Step}/{ev.Steps}] {ev.Text}  ({clock.Elapsed:m\\:ss})");
                break;
            case "progress":
                Bar.Value = ev.Percent;
                break;
            case "done":
                Append($"finished in {ev.Seconds:0.0} s");
                break;
            default:
                Append("    " + ev.Text);
                break;
        }
    }

    void PlayPatched(object sender, RoutedEventArgs e) =>
        StartGame(OutBox.Text, File.Exists(OutFd) ? OutFd : FdBox.Text);

    void StartGame(string image, string fd)
    {
        if (!File.Exists(image)) { Warn("No patched image yet - run \"Patch & Play\" first."); return; }
        if (!File.Exists(fd)) { Warn("Select the boot floppy image (FD.fdi)."); return; }
        if (running is { HasExited: false }) { Append("DOSBox-X is already running."); return; }
        var cur = Current();
        try { Bundle.PrepareRun(root, image, fd, cur.Music == "fm"); }
        catch (IOException ex) { Append("cannot stage the images: " + ex.Message + " (is DOSBox-X still open?)"); return; }
        SaveSettings();
        // WPF reports the work area in device-independent units; convert to physical pixels
        var dpi = System.Windows.Media.VisualTreeHelper.GetDpi(this);
        var wa = SystemParameters.WorkArea;
        var err = Bundle.StartDosbox(root, out running,
            Video.Args(cur, wa.Width * dpi.DpiScaleX, wa.Height * dpi.DpiScaleY) + Audio.Args(cur));
        Append(err ?? "started DOSBox-X");
        if (err == null) StepText.Text = "Game running";
    }

    // ------------------------------------------------------------------ helpers
    void SetBusy(bool busy)
    {
        PatchBtn.IsEnabled = PlayBtn.IsEnabled = LangBox.IsEnabled = !busy;
        Bar.Foreground = (System.Windows.Media.Brush)FindResource("Accent");
    }

    // ---- log: step chips + live lines (mockup 2) ------------------------------------------
    static readonly string[] ChipNames = { "Reading images", "Fan translation", "Merging", "Checking", "Building", "Writing" };
    readonly List<(Border box, TextBlock mark, TextBlock label)> chips = new();
    int chipCur = -1;
    const int LiveLines = 5;

    static System.Windows.Media.SolidColorBrush Hex(string c) =>
        (System.Windows.Media.SolidColorBrush)new System.Windows.Media.BrushConverter().ConvertFromString(c);

    void BuildChips()
    {
        Chips.Children.Clear(); chips.Clear();
        for (int i = 0; i < ChipNames.Length; i++)
        {
            var mark = new TextBlock { Text = (i + 1).ToString(), FontSize = 11, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
            var dot = new Border { Width = 18, Height = 18, CornerRadius = new CornerRadius(9), Child = mark, Margin = new Thickness(0, 0, 7, 0) };
            var label = new TextBlock { Text = ChipNames[i], FontSize = 12, TextTrimming = TextTrimming.CharacterEllipsis, VerticalAlignment = VerticalAlignment.Center };
            var row = new DockPanel(); DockPanel.SetDock(dot, Dock.Left); row.Children.Add(dot); row.Children.Add(label);
            var box = new Border { CornerRadius = new CornerRadius(6), Padding = new Thickness(9, 6, 9, 6), Margin = new Thickness(0, 0, i == ChipNames.Length - 1 ? 0 : 6, 0), BorderThickness = new Thickness(1), Child = row };
            Chips.Children.Add(box); chips.Add((box, mark, label));
            SetChip(i, "idle");
        }
    }

    void SetChip(int i, string state)
    {
        var (box, mark, label) = chips[i]; var dot = (Border)mark.Parent;
        switch (state)
        {
            case "active":
                box.Background = Hex("#24C8323C"); box.BorderBrush = Hex("#B3C8323C"); label.Foreground = Hex("#FFFFFF");
                dot.Background = Hex("#C8323C"); mark.Foreground = Hex("#FFFFFF"); mark.Text = (i + 1).ToString();
                var pulse = new System.Windows.Media.Animation.DoubleAnimation(1, 0.45, TimeSpan.FromMilliseconds(700))
                    { AutoReverse = true, RepeatBehavior = System.Windows.Media.Animation.RepeatBehavior.Forever };
                if (SystemParameters.ClientAreaAnimation) dot.BeginAnimation(OpacityProperty, pulse);
                break;
            case "done":
                dot.BeginAnimation(OpacityProperty, null); dot.Opacity = 1;
                box.Background = Hex("#0AFFFFFF"); box.BorderBrush = Hex("#12FFFFFF"); label.Foreground = Hex("#A3ABBA");
                dot.Background = Hex("#4CAF7A"); mark.Foreground = Hex("#06210F"); mark.Text = "\u2713";
                break;
            default:
                dot.BeginAnimation(OpacityProperty, null); dot.Opacity = 1;
                box.Background = Hex("#0AFFFFFF"); box.BorderBrush = Hex("#12FFFFFF"); label.Foreground = Hex("#7D8596");
                dot.Background = Hex("#14FFFFFF"); mark.Foreground = Hex("#A3ABBA"); mark.Text = (i + 1).ToString();
                break;
        }
    }

    void ResetLog()
    {
        LogBox.Clear(); LiveLog.Items.Clear(); chipCur = -1;
        for (int i = 0; i < chips.Count; i++) SetChip(i, "idle");
    }

    // step index 1-based from the patcher (-1 = none); done = all finished
    void MarkStep(int step, bool done = false)
    {
        if (chips.Count == 0) return;
        if (done) { for (int i = 0; i < chips.Count; i++) SetChip(i, "done"); chipCur = -1; return; }
        if (step < 1 || step > chips.Count) return;
        if (chipCur >= 0) SetChip(chipCur, "done");
        chipCur = step - 1; SetChip(chipCur, "active");
        LiveLog.Items.Clear();                                   // live view shows only the running step
    }

    void ToggleFull(object s, RoutedEventArgs e)
    {
        bool full = LogScroll.Visibility != Visibility.Visible;
        LogScroll.Visibility = full ? Visibility.Visible : Visibility.Collapsed;
        LiveLog.Visibility = full ? Visibility.Collapsed : Visibility.Visible;
        MoreBtn.Content = full ? "Back to live view" : "Show full log";
        if (full) { LogScroll.UpdateLayout(); LogScroll.ScrollToEnd(); }
    }

    void Append(string line)
    {
        if (line.Length == 0 && LogBox.Text.Length == 0) return;
        // full log, with smooth follow unless the user scrolled up to read
        bool follow = LogScroll.VerticalOffset >= LogScroll.ScrollableHeight - 24;
        LogBox.AppendText(line + Environment.NewLine);
        if (follow && LogScroll.Visibility == Visibility.Visible)
        {
            LogScroll.UpdateLayout();
            if (SystemParameters.ClientAreaAnimation)
                LogScroll.BeginAnimation(LogOffsetProperty, new System.Windows.Media.Animation.DoubleAnimation(
                    LogScroll.VerticalOffset, LogScroll.ScrollableHeight, TimeSpan.FromMilliseconds(220))
                    { EasingFunction = new System.Windows.Media.Animation.CubicEase { EasingMode = System.Windows.Media.Animation.EasingMode.EaseOut } });
            else LogScroll.ScrollToEnd();
        }
        if (line.Trim().Length == 0 || line.StartsWith("[")) return;       // step headers live in the chips
        var t = new TextBlock { Text = line.Trim(), TextWrapping = TextWrapping.Wrap,
                                Foreground = line.StartsWith("PATCH FAILED") ? Hex("#E0A84B") : Hex("#A3ABBA") };
        LiveLog.Items.Add(t);
        while (LiveLog.Items.Count > LiveLines) LiveLog.Items.RemoveAt(0);
        for (int i = 0; i < LiveLog.Items.Count; i++)                      // newest line is the brightest
            if (LiveLog.Items[i] is TextBlock tb && !tb.Text.StartsWith("PATCH FAILED")) tb.Foreground = Hex(i == LiveLog.Items.Count - 1 ? "#ECEEF2" : "#A3ABBA");
    }

    // animatable proxy: the ScrollViewer offset itself is not a dependency property
    static readonly DependencyProperty LogOffsetProperty = DependencyProperty.RegisterAttached(
        "LogOffset", typeof(double), typeof(MainWindow),
        new PropertyMetadata(0.0, (d, e) => ((System.Windows.Controls.ScrollViewer)d).ScrollToVerticalOffset((double)e.NewValue)));
    void Warn(string msg) => MessageBox.Show(this, msg, Title, MessageBoxButton.OK, MessageBoxImage.Information);
}
