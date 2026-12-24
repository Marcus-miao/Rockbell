// Rockbell Studio — Native Multi-Version SolidWorks (2018-2026+) Right-Side Task Pane Add-in
// 100% Offline, Zero Proprietary Interop DLLs (pure IDispatch + built-in .NET Framework 4.x csc.exe).
// MIT License. SOLIDWORKS(R) is a registered trademark of Dassault Systemes SolidWorks Corporation.

using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace Rockbell.SwAddin
{
    internal static class ComUtil
    {
        public static object Inv(object comObj, string memberName, params object[] args)
        {
            if (comObj == null)
            {
                return null;
            }
            return comObj.GetType().InvokeMember(
                memberName,
                BindingFlags.InvokeMethod | BindingFlags.GetProperty,
                null,
                comObj,
                args
            );
        }
    }
    // Exact COM vtable definition from SolidWorks swpublished.tlb (invariant across SW 2018-2026+)
    [ComImport]
    [Guid("DA306A0D-EAC5-4406-8610-B1DA805D9270")]
    [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface ISwAddin
    {
        [return: MarshalAs(UnmanagedType.VariantBool)]
        bool ConnectToSW([MarshalAs(UnmanagedType.IDispatch)] object ThisSW, int Cookie);

        [return: MarshalAs(UnmanagedType.VariantBool)]
        bool DisconnectFromSW();
    }

    internal static class LocalEngineHost
    {
        public const string BaseUrl = "http://127.0.0.1:8788";
        private static Process _spawnedProc;
        private static readonly object _sync = new object();

        public static string GetRepoRoot()
        {
            string dllPath = Assembly.GetExecutingAssembly().Location;
            string binDir = Path.GetDirectoryName(dllPath) ?? AppDomain.CurrentDomain.BaseDirectory;
            // Expected layout: <repo>/addin/bin/RockbellTaskpaneAddin.dll
            DirectoryInfo d = new DirectoryInfo(binDir);
            if (d.Name.Equals("bin", StringComparison.OrdinalIgnoreCase) && d.Parent != null)
            {
                if (d.Parent.Name.Equals("addin", StringComparison.OrdinalIgnoreCase) && d.Parent.Parent != null)
                {
                    return d.Parent.Parent.FullName;
                }
                return d.Parent.FullName;
            }
            return binDir;
        }

        public static string EnsureTabIconBmp()
        {
            string dllDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? Path.GetTempPath();
            string bmpPath = Path.Combine(dllDir, "rockbell_taskpane_24.bmp");
            try
            {
                using (Bitmap bmp = new Bitmap(24, 24, PixelFormat.Format24bppRgb))
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.Clear(Color.FromArgb(17, 24, 39));
                    using (SolidBrush orangeBrush = new SolidBrush(Color.FromArgb(249, 115, 22)))
                    {
                        g.FillRectangle(orangeBrush, 0, 0, 5, 24);
                    }
                    using (Pen orangePen = new Pen(Color.FromArgb(249, 115, 22), 2.2f))
                    {
                        orangePen.DashStyle = DashStyle.Dash;
                        g.DrawEllipse(orangePen, 7, 5, 13, 13);
                    }
                    using (SolidBrush whiteBrush = new SolidBrush(Color.White))
                    using (Pen whitePen = new Pen(Color.White, 1.8f))
                    {
                        g.FillEllipse(whiteBrush, 12, 10, 4, 4);
                        g.DrawLine(whitePen, 9, 17, 18, 8);
                    }
                    bmp.Save(bmpPath, ImageFormat.Bmp);
                }
            }
            catch
            {
                return "";
            }
            return bmpPath;
        }

        public static bool PingOnce(int timeoutMs)
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(BaseUrl + "/api/ping");
                req.Method = "GET";
                req.Timeout = timeoutMs;
                req.ReadWriteTimeout = timeoutMs;
                req.Proxy = null; // Pure 127.0.0.1 loopback: bypass any proxy, 100% offline!
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                {
                    return resp.StatusCode == HttpStatusCode.OK;
                }
            }
            catch
            {
                return false;
            }
        }

        private static string ResolvePythonExe(string repoRoot)
        {
            string dllDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? "";
            string cfgFile = Path.Combine(dllDir, "python_path.txt");
            if (File.Exists(cfgFile))
            {
                string saved = (File.ReadAllText(cfgFile, Encoding.UTF8) ?? "").Trim();
                if (saved.Length > 0 && File.Exists(saved))
                {
                    return saved;
                }
            }
            string[] candidates = new string[]
            {
                Path.Combine(repoRoot, ".venv", "Scripts", "python.exe"),
                Path.GetFullPath(Path.Combine(repoRoot, "..", ".venv", "Scripts", "python.exe")),
            };
            for (int i = 0; i < candidates.Length; i++)
            {
                if (File.Exists(candidates[i]))
                {
                    return candidates[i];
                }
            }
            return "python.exe";
        }

        public static bool EnsureRunning()
        {
            if (PingOnce(450))
            {
                return true;
            }
            lock (_sync)
            {
                if (PingOnce(350))
                {
                    return true;
                }
                string repoRoot = GetRepoRoot();
                string appPy = Path.Combine(repoRoot, "app.py");
                if (!File.Exists(appPy))
                {
                    return false;
                }
                string pyExe = ResolvePythonExe(repoRoot);
                try
                {
                    ProcessStartInfo psi = new ProcessStartInfo();
                    psi.FileName = pyExe;
                    psi.Arguments = "\"" + appPy + "\" --no-browser --port 8788";
                    psi.WorkingDirectory = repoRoot;
                    psi.CreateNoWindow = true;
                    psi.UseShellExecute = false;
                    psi.WindowStyle = ProcessWindowStyle.Hidden;
                    _spawnedProc = Process.Start(psi);
                }
                catch
                {
                    return false;
                }
            }
            for (int attempt = 0; attempt < 25; attempt++)
            {
                Thread.Sleep(200);
                if (PingOnce(450))
                {
                    return true;
                }
            }
            return false;
        }

        public static void ShutdownIfOwned()
        {
            lock (_sync)
            {
                try
                {
                    if (_spawnedProc != null && !_spawnedProc.HasExited)
                    {
                        _spawnedProc.Kill();
                        _spawnedProc.Dispose();
                    }
                }
                catch
                {
                }
                _spawnedProc = null;
            }
        }

        public static Dictionary<string, object> RequestJson(string method, string path, object payload, int timeoutMs)
        {
            EnsureRunning();
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create(BaseUrl + path);
            req.Method = method;
            req.Timeout = timeoutMs;
            req.ReadWriteTimeout = timeoutMs;
            req.Proxy = null; // 100% offline localhost loopback
            JavaScriptSerializer ser = new JavaScriptSerializer();
            ser.MaxJsonLength = 32 * 1024 * 1024;

            if (method == "POST")
            {
                string jsonBody = payload != null ? ser.Serialize(payload) : "{}";
                byte[] bytes = Encoding.UTF8.GetBytes(jsonBody);
                req.ContentType = "application/json; charset=utf-8";
                req.ContentLength = bytes.Length;
                using (Stream reqStream = req.GetRequestStream())
                {
                    reqStream.Write(bytes, 0, bytes.Length);
                }
            }

            try
            {
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                {
                    string txt = sr.ReadToEnd();
                    return ser.Deserialize<Dictionary<string, object>>(txt);
                }
            }
            catch (WebException wex)
            {
                if (wex.Response != null)
                {
                    using (StreamReader sr = new StreamReader(wex.Response.GetResponseStream(), Encoding.UTF8))
                    {
                        string errTxt = sr.ReadToEnd();
                        try
                        {
                            return ser.Deserialize<Dictionary<string, object>>(errTxt);
                        }
                        catch
                        {
                        }
                    }
                }
                Dictionary<string, object> fail = new Dictionary<string, object>();
                fail["ok"] = false;
                fail["error"] = wex.Message;
                return fail;
            }
        }

        public static byte[] DownloadBytes(string path, int timeoutMs)
        {
            EnsureRunning();
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create(BaseUrl + path);
            req.Method = "GET";
            req.Timeout = timeoutMs;
            req.ReadWriteTimeout = timeoutMs;
            req.Proxy = null;
            using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
            using (Stream s = resp.GetResponseStream())
            using (MemoryStream ms = new MemoryStream())
            {
                s.CopyTo(ms);
                return ms.ToArray();
            }
        }

        public static void OpenFullStudioWindow()
        {
            EnsureRunning();
            string url = BaseUrl + "/";
            string[] edgePaths = new string[]
            {
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Microsoft", "Edge", "Application", "msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Microsoft", "Edge", "Application", "msedge.exe"),
            };
            for (int i = 0; i < edgePaths.Length; i++)
            {
                if (File.Exists(edgePaths[i]))
                {
                    try
                    {
                        Process.Start(edgePaths[i], "--app=" + url);
                        return;
                    }
                    catch
                    {
                    }
                }
            }
            try
            {
                Process.Start(url);
            }
            catch
            {
            }
        }
    }

    [ComVisible(true)]
    [Guid("09D4F312-91F0-4E77-8C13-53F290C11D55")]
    [ProgId("Rockbell.TaskpaneUI4")]
    public class RockbellTaskpaneUI : UserControl
    {
        private static readonly Color BgCanvas = Color.FromArgb(243, 244, 246);
        private static readonly Color BgCard = Color.White;
        private static readonly Color Graphite = Color.FromArgb(17, 24, 39);
        private static readonly Color Orange = Color.FromArgb(234, 88, 12);
        private static readonly Color OrangeSoft = Color.FromArgb(255, 247, 237);
        private static readonly Color Emerald = Color.FromArgb(5, 150, 105);
        private static readonly Color Crimson = Color.FromArgb(220, 38, 38);
        private static readonly Color Amber = Color.FromArgb(217, 119, 6);
        private static readonly Color Muted = Color.FromArgb(100, 116, 139);

        private object _swApp;
        private System.Windows.Forms.Timer _docWatchTimer;
        private string _lastDocTitle = "__INIT__";
        private bool _busyRefreshing;

        // Top Telemetry Bar
        private Label _lblDocName;
        private Label _lblScoreBadge;
        private Label _lblStatusLine;

        // Tab 1: Recipe Coach & Incremental Multi-Step Modeler
        private ComboBox _cboPresets;
        private TextBox _txtRecipePrompt;
        private RichTextBox _rtbRecipeSteps;
        private Button _btnBuildLive;
        private ArrayList _templatesList = new ArrayList();
        private ArrayList _incTemplatesList = new ArrayList();
        private Dictionary<string, object> _currentBuilderCfg;

        // Tab 2: Feature Finder & Hole Chart
        private TextBox _txtFeatSearch;
        private RichTextBox _rtbFeatResults;
        private DataGridView _gridFasteners;
        private ArrayList _allFeatures = new ArrayList();

        // Tab 3: Audit, Material & Feature Tree Cleanup
        private ComboBox _cboMaterials;
        private Panel _pnlIssuesList;
        private ArrayList _materialsList = new ArrayList();
        private ArrayList _componentsList = new ArrayList();

        // Tab 4: 1-Click Deliverables
        private Label _lblExportFeedback;

        public RockbellTaskpaneUI()
        {
            this.BackColor = BgCanvas;
            this.Font = new Font("Microsoft YaHei UI", 9F, FontStyle.Regular);
            this.Dock = DockStyle.Fill;
            BuildLayout();
            StartInitialLoad();
        }

        public void AttachSwApp(object swApp)
        {
            _swApp = swApp;
            _docWatchTimer = new System.Windows.Forms.Timer();
            _docWatchTimer.Interval = 2500;
            _docWatchTimer.Tick += OnDocWatchTick;
            _docWatchTimer.Start();
        }

        private void OnDocWatchTick(object sender, EventArgs e)
        {
            if (_swApp == null || _busyRefreshing)
            {
                return;
            }
            string curTitle = "";
            try
            {
                object doc = ComUtil.Inv(_swApp, "ActiveDoc");
                if (doc != null)
                {
                    curTitle = Convert.ToString(ComUtil.Inv(doc, "GetTitle")) ?? "";
                }
            }
            catch
            {
                return;
            }
            if (curTitle != _lastDocTitle)
            {
                _lastDocTitle = curTitle;
                TriggerRefreshReport(false);
            }
        }

        private Button MakeBtn(string text, Color bg, Color fg, int height)
        {
            Button b = new Button();
            b.Text = text;
            b.BackColor = bg;
            b.ForeColor = fg;
            b.FlatStyle = FlatStyle.Flat;
            b.FlatAppearance.BorderSize = (bg == Color.White) ? 1 : 0;
            b.FlatAppearance.BorderColor = Color.FromArgb(203, 213, 225);
            b.Font = new Font("Microsoft YaHei UI", 8.8F, FontStyle.Bold);
            b.Height = height;
            b.Cursor = Cursors.Hand;
            return b;
        }

        private void BuildLayout()
        {
            // Top Header Panel (responsive down to 220px narrow Task Pane width)
            Panel hdr = new Panel();
            hdr.Dock = DockStyle.Top;
            hdr.Height = 96;
            hdr.BackColor = Graphite;
            hdr.Padding = new Padding(10, 6, 8, 6);

            Panel accentStripe = new Panel();
            accentStripe.Dock = DockStyle.Left;
            accentStripe.Width = 4;
            accentStripe.BackColor = Color.FromArgb(249, 115, 22);

            Panel innerHdr = new Panel();
            innerHdr.Dock = DockStyle.Fill;
            innerHdr.Padding = new Padding(6, 0, 0, 0);

            Panel topBar = new Panel();
            topBar.Dock = DockStyle.Top;
            topBar.Height = 20;

            Label lblBrand = new Label();
            lblBrand.Text = "ROCKBELL";
            lblBrand.ForeColor = Color.FromArgb(249, 115, 22);
            lblBrand.Font = new Font("Consolas", 9.5F, FontStyle.Bold);
            lblBrand.Dock = DockStyle.Left;
            lblBrand.AutoSize = true;

            _lblScoreBadge = new Label();
            _lblScoreBadge.Text = "待扫描";
            _lblScoreBadge.BackColor = Color.FromArgb(31, 41, 55);
            _lblScoreBadge.ForeColor = Color.FromArgb(52, 211, 153);
            _lblScoreBadge.Font = new Font("Microsoft YaHei UI", 8.2F, FontStyle.Bold);
            _lblScoreBadge.Padding = new Padding(5, 1, 5, 1);
            _lblScoreBadge.Dock = DockStyle.Right;
            _lblScoreBadge.AutoSize = true;

            topBar.Controls.Add(_lblScoreBadge);
            topBar.Controls.Add(lblBrand);

            _lblDocName = new Label();
            _lblDocName.Text = "正在启动本地离线引擎...";
            _lblDocName.ForeColor = Color.White;
            _lblDocName.Font = new Font("Microsoft YaHei UI", 9F, FontStyle.Bold);
            _lblDocName.Dock = DockStyle.Top;
            _lblDocName.Height = 24;
            _lblDocName.TextAlign = ContentAlignment.MiddleLeft;
            _lblDocName.AutoEllipsis = true;

            TableLayoutPanel hdrBtns = new TableLayoutPanel();
            hdrBtns.Dock = DockStyle.Bottom;
            hdrBtns.Height = 30;
            hdrBtns.ColumnCount = 2;
            hdrBtns.RowCount = 1;
            hdrBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50F));
            hdrBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50F));
            hdrBtns.Margin = new Padding(0);

            Button btnScan = MakeBtn("↻ 扫描模型", Orange, Color.White, 27);
            btnScan.Dock = DockStyle.Fill;
            btnScan.Margin = new Padding(0, 1, 3, 1);
            btnScan.Click += delegate { TriggerRefreshReport(true); };

            Button btnFull = MakeBtn("↗ 大屏工作台", Color.FromArgb(31, 41, 55), Color.White, 27);
            btnFull.Dock = DockStyle.Fill;
            btnFull.Margin = new Padding(3, 1, 0, 1);
            btnFull.FlatAppearance.BorderSize = 1;
            btnFull.FlatAppearance.BorderColor = Color.FromArgb(75, 85, 99);
            btnFull.Click += delegate { LocalEngineHost.OpenFullStudioWindow(); };

            hdrBtns.Controls.Add(btnScan, 0, 0);
            hdrBtns.Controls.Add(btnFull, 1, 0);

            innerHdr.Controls.Add(hdrBtns);
            innerHdr.Controls.Add(_lblDocName);
            innerHdr.Controls.Add(topBar);

            hdr.Controls.Add(innerHdr);
            hdr.Controls.Add(accentStripe);

            // Bottom Status Bar
            _lblStatusLine = new Label();
            _lblStatusLine.Dock = DockStyle.Bottom;
            _lblStatusLine.Height = 24;
            _lblStatusLine.BackColor = Color.White;
            _lblStatusLine.ForeColor = Muted;
            _lblStatusLine.Font = new Font("Microsoft YaHei UI", 8.2F, FontStyle.Regular);
            _lblStatusLine.TextAlign = ContentAlignment.MiddleLeft;
            _lblStatusLine.Padding = new Padding(8, 0, 8, 0);
            _lblStatusLine.Text = "● 100% 本地离线模式 (127.0.0.1)";

            // Main 4-Tab Control (clean titles with zero BMP-incompatible emojis)
            TabControl tabs = new TabControl();
            tabs.Dock = DockStyle.Fill;
            tabs.Font = new Font("Microsoft YaHei UI", 8.6F, FontStyle.Bold);

            TabPage tabRecipe = new TabPage("建模步骤");
            TabPage tabFinder = new TabPage("秒找/孔径");
            TabPage tabAudit = new TabPage("体检/扫除");
            TabPage tabExport = new TabPage("一键出图");

            BuildRecipeTab(tabRecipe);
            BuildFinderTab(tabFinder);
            BuildAuditTab(tabAudit);
            BuildExportTab(tabExport);

            tabs.TabPages.Add(tabRecipe);
            tabs.TabPages.Add(tabFinder);
            tabs.TabPages.Add(tabAudit);
            tabs.TabPages.Add(tabExport);

            this.Controls.Add(tabs);
            this.Controls.Add(_lblStatusLine);
            this.Controls.Add(hdr);
        }

        private void BuildRecipeTab(TabPage page)
        {
            page.BackColor = BgCanvas;
            page.Padding = new Padding(6);

            Panel topBox = new Panel();
            topBox.Dock = DockStyle.Top;
            topBox.Height = 198;
            topBox.BackColor = BgCard;
            topBox.Padding = new Padding(8, 6, 8, 6);

            Label l1 = new Label();
            l1.Text = "选第1步基体或第2步叠加模板（或自由输入）：";
            l1.ForeColor = Muted;
            l1.Font = new Font("Microsoft YaHei UI", 8F, FontStyle.Bold);
            l1.Dock = DockStyle.Top;
            l1.Height = 18;

            _cboPresets = new ComboBox();
            _cboPresets.Dock = DockStyle.Top;
            _cboPresets.DropDownStyle = ComboBoxStyle.DropDownList;
            _cboPresets.Font = new Font("Microsoft YaHei UI", 8.5F, FontStyle.Regular);
            _cboPresets.SelectedIndexChanged += OnPresetSelected;

            Panel sp1 = new Panel();
            sp1.Dock = DockStyle.Top;
            sp1.Height = 5;

            _txtRecipePrompt = new TextBox();
            _txtRecipePrompt.Dock = DockStyle.Top;
            _txtRecipePrompt.Multiline = true;
            _txtRecipePrompt.Height = 62;
            _txtRecipePrompt.ScrollBars = ScrollBars.Vertical;
            _txtRecipePrompt.Font = new Font("Microsoft YaHei UI", 8.8F, FontStyle.Regular);
            _txtRecipePrompt.Text = "在当前模型正中间上下打一个直径16的贯穿圆孔";

            TableLayoutPanel btnGrid = new TableLayoutPanel();
            btnGrid.Dock = DockStyle.Bottom;
            btnGrid.Height = 66;
            btnGrid.ColumnCount = 2;
            btnGrid.RowCount = 2;
            btnGrid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50F));
            btnGrid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50F));
            btnGrid.RowStyles.Add(new RowStyle(SizeType.Percent, 50F));
            btnGrid.RowStyles.Add(new RowStyle(SizeType.Percent, 50F));

            Button btnGen = MakeBtn("▶ 生成步骤", Orange, Color.White, 28);
            btnGen.Dock = DockStyle.Fill;
            btnGen.Margin = new Padding(0, 2, 3, 2);
            btnGen.Click += delegate { RequestRecipeSteps(false); };

            _btnBuildLive = MakeBtn("⚡ 新建画出", Graphite, Color.White, 28);
            _btnBuildLive.Dock = DockStyle.Fill;
            _btnBuildLive.Margin = new Padding(3, 2, 0, 2);
            _btnBuildLive.Click += delegate { BuildParametricInSw(); };

            Button btnAppend = MakeBtn("+ 叠加此步", Emerald, Color.White, 28);
            btnAppend.Dock = DockStyle.Fill;
            btnAppend.Margin = new Padding(0, 2, 3, 1);
            btnAppend.Click += delegate { AppendStepInSw(); };

            Button btnUndo = MakeBtn("↩ 撤销上步", Color.White, Graphite, 28);
            btnUndo.Dock = DockStyle.Fill;
            btnUndo.Margin = new Padding(3, 2, 0, 1);
            btnUndo.Click += delegate { UndoLastStepInSw(); };

            btnGrid.Controls.Add(btnGen, 0, 0);
            btnGrid.Controls.Add(_btnBuildLive, 1, 0);
            btnGrid.Controls.Add(btnAppend, 0, 1);
            btnGrid.Controls.Add(btnUndo, 1, 1);

            topBox.Controls.Add(btnGrid);
            topBox.Controls.Add(_txtRecipePrompt);
            topBox.Controls.Add(sp1);
            topBox.Controls.Add(_cboPresets);
            topBox.Controls.Add(l1);

            Panel gap = new Panel();
            gap.Dock = DockStyle.Top;
            gap.Height = 6;

            _rtbRecipeSteps = new RichTextBox();
            _rtbRecipeSteps.Dock = DockStyle.Fill;
            _rtbRecipeSteps.ReadOnly = true;
            _rtbRecipeSteps.BackColor = Color.White;
            _rtbRecipeSteps.BorderStyle = BorderStyle.FixedSingle;
            _rtbRecipeSteps.Font = new Font("Microsoft YaHei UI", 8.8F, FontStyle.Regular);

            page.Controls.Add(_rtbRecipeSteps);
            page.Controls.Add(gap);
            page.Controls.Add(topBox);
        }

        private void BuildFinderTab(TabPage page)
        {
            page.BackColor = BgCanvas;
            page.Padding = new Padding(8);

            Panel searchBox = new Panel();
            searchBox.Dock = DockStyle.Top;
            searchBox.Height = 56;
            searchBox.BackColor = BgCard;
            searchBox.Padding = new Padding(8, 6, 8, 6);

            Label lblS = new Label();
            lblS.Text = "输入大白话（如：掏空 / 沉头孔 / 歪了 / 合并 / 特征树没了）：";
            lblS.ForeColor = Muted;
            lblS.Font = new Font("Microsoft YaHei UI", 8F, FontStyle.Bold);
            lblS.Dock = DockStyle.Top;
            lblS.Height = 17;

            _txtFeatSearch = new TextBox();
            _txtFeatSearch.Dock = DockStyle.Top;
            _txtFeatSearch.Font = new Font("Microsoft YaHei UI", 9.2F, FontStyle.Regular);
            _txtFeatSearch.TextChanged += delegate { FilterFeaturesLocal(); };

            searchBox.Controls.Add(_txtFeatSearch);
            searchBox.Controls.Add(lblS);

            // Bottom M2-M8 Fastener Quick Table
            Panel botFastener = new Panel();
            botFastener.Dock = DockStyle.Bottom;
            botFastener.Height = 175;
            botFastener.BackColor = BgCard;
            botFastener.Padding = new Padding(4);

            Label lblF = new Label();
            lblF.Text = "★ M2-M8 螺丝通孔 / 3D打印孔 / 沉头 / 热熔螺母 (mm)";
            lblF.Dock = DockStyle.Top;
            lblF.Height = 20;
            lblF.ForeColor = Graphite;
            lblF.Font = new Font("Microsoft YaHei UI", 8.2F, FontStyle.Bold);

            _gridFasteners = new DataGridView();
            _gridFasteners.Dock = DockStyle.Fill;
            _gridFasteners.ReadOnly = true;
            _gridFasteners.AllowUserToAddRows = false;
            _gridFasteners.AllowUserToDeleteRows = false;
            _gridFasteners.RowHeadersVisible = false;
            _gridFasteners.BackgroundColor = Color.White;
            _gridFasteners.BorderStyle = BorderStyle.None;
            _gridFasteners.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill;
            _gridFasteners.Font = new Font("Consolas", 8.5F, FontStyle.Regular);
            _gridFasteners.ColumnHeadersHeight = 24;
            _gridFasteners.RowTemplate.Height = 20;

            botFastener.Controls.Add(_gridFasteners);
            botFastener.Controls.Add(lblF);

            Panel gap1 = new Panel();
            gap1.Dock = DockStyle.Top;
            gap1.Height = 6;

            Panel gap2 = new Panel();
            gap2.Dock = DockStyle.Bottom;
            gap2.Height = 6;

            _rtbFeatResults = new RichTextBox();
            _rtbFeatResults.Dock = DockStyle.Fill;
            _rtbFeatResults.ReadOnly = true;
            _rtbFeatResults.BackColor = Color.White;
            _rtbFeatResults.BorderStyle = BorderStyle.FixedSingle;
            _rtbFeatResults.Font = new Font("Microsoft YaHei UI", 8.8F, FontStyle.Regular);

            page.Controls.Add(_rtbFeatResults);
            page.Controls.Add(gap1);
            page.Controls.Add(searchBox);
            page.Controls.Add(gap2);
            page.Controls.Add(botFastener);
        }

        private void BuildAuditTab(TabPage page)
        {
            page.BackColor = BgCanvas;
            page.Padding = new Padding(8);

            Panel toolsCard = new Panel();
            toolsCard.Dock = DockStyle.Top;
            toolsCard.Height = 104;
            toolsCard.BackColor = BgCard;
            toolsCard.Padding = new Padding(8);

            Button btnCleanTree = MakeBtn("★ 一键规范重命名特征树 & 清理废草图", Orange, Color.White, 30);
            btnCleanTree.Dock = DockStyle.Top;
            btnCleanTree.Click += delegate { RunOneClickFeatureTreeCleanup(); };

            Panel sp = new Panel();
            sp.Dock = DockStyle.Top;
            sp.Height = 8;

            Label lblMat = new Label();
            lblMat.Text = "快速赋予常用材料（自动写密度算真实质量）：";
            lblMat.ForeColor = Muted;
            lblMat.Font = new Font("Microsoft YaHei UI", 8F, FontStyle.Bold);
            lblMat.Dock = DockStyle.Top;
            lblMat.Height = 17;

            Panel matRow = new Panel();
            matRow.Dock = DockStyle.Top;
            matRow.Height = 28;

            Button btnApplyMat = MakeBtn("✓ 赋材质", Graphite, Color.White, 26);
            btnApplyMat.Dock = DockStyle.Right;
            btnApplyMat.Width = 82;
            btnApplyMat.Click += delegate { ApplyQuickMaterial(); };

            _cboMaterials = new ComboBox();
            _cboMaterials.Dock = DockStyle.Fill;
            _cboMaterials.DropDownStyle = ComboBoxStyle.DropDownList;
            _cboMaterials.Font = new Font("Microsoft YaHei UI", 8.6F, FontStyle.Regular);

            matRow.Controls.Add(_cboMaterials);
            matRow.Controls.Add(btnApplyMat);

            toolsCard.Controls.Add(matRow);
            toolsCard.Controls.Add(lblMat);
            toolsCard.Controls.Add(sp);
            toolsCard.Controls.Add(btnCleanTree);

            Panel gap = new Panel();
            gap.Dock = DockStyle.Top;
            gap.Height = 6;

            _pnlIssuesList = new Panel();
            _pnlIssuesList.Dock = DockStyle.Fill;
            _pnlIssuesList.AutoScroll = true;
            _pnlIssuesList.BackColor = Color.White;
            _pnlIssuesList.BorderStyle = BorderStyle.FixedSingle;
            _pnlIssuesList.Padding = new Padding(6);

            page.Controls.Add(_pnlIssuesList);
            page.Controls.Add(gap);
            page.Controls.Add(toolsCard);
        }

        private void BuildExportTab(TabPage page)
        {
            page.BackColor = BgCanvas;
            page.Padding = new Padding(10);

            Panel box = new Panel();
            box.Dock = DockStyle.Fill;
            box.BackColor = BgCard;
            box.Padding = new Padding(12);
            box.AutoScroll = true;

            Label intro = new Label();
            intro.Text = "在 SolidWorks 内部一键直出实验报告、答辩海报、BOM 清单与加工压缩包（生成后自动为您打开文件或所在目录）：";
            intro.ForeColor = Muted;
            intro.Font = new Font("Microsoft YaHei UI", 8.5F, FontStyle.Regular);
            intro.Dock = DockStyle.Top;
            intro.Height = 38;

            Button bPoster = MakeBtn("▶ 生成 1920×1200 工程规格海报 (.PNG)", Orange, Color.White, 36);
            bPoster.Dock = DockStyle.Top;
            bPoster.Click += delegate { RunDeliverableAction("poster"); };

            Button bViews = MakeBtn("▶ 导出实验报告纯净无杂线四视图 (.PNG)", Graphite, Color.White, 34);
            bViews.Dock = DockStyle.Top;
            bViews.Click += delegate { RunDeliverableAction("views"); };

            Button bBom = MakeBtn("▶ 导出整机结构化 Excel BOM 表 (.xlsx)", Color.White, Graphite, 34);
            bBom.Dock = DockStyle.Top;
            bBom.Click += delegate { RunDeliverableAction("bom"); };

            Button bHw = MakeBtn("▶ 打包「交作业防丢件 + 低版本 .x_t 急救包」", Emerald, Color.White, 34);
            bHw.Dock = DockStyle.Top;
            bHw.Click += delegate { RunDeliverableAction("homework"); };

            Button bRel = MakeBtn("▶ 打包「按工艺分文件夹发厂加工 ZIP」", Orange, Color.White, 36);
            bRel.Dock = DockStyle.Top;
            bRel.Click += delegate { RunDeliverableAction("release"); };

            Button bFull = MakeBtn("↗ 打开大屏工作台（Excel Diff / 自定义模板）", Color.White, Orange, 34);
            bFull.Dock = DockStyle.Top;
            bFull.Click += delegate { LocalEngineHost.OpenFullStudioWindow(); };

            _lblExportFeedback = new Label();
            _lblExportFeedback.Dock = DockStyle.Top;
            _lblExportFeedback.Height = 64;
            _lblExportFeedback.ForeColor = Emerald;
            _lblExportFeedback.Font = new Font("Microsoft YaHei UI", 8.5F, FontStyle.Bold);
            _lblExportFeedback.Padding = new Padding(2, 10, 2, 2);

            Control[] items = new Control[] { bPoster, bViews, bBom, bHw, bRel, bFull };
            box.Controls.Add(_lblExportFeedback);
            for (int i = items.Length - 1; i >= 0; i--)
            {
                Panel sp = new Panel();
                sp.Dock = DockStyle.Top;
                sp.Height = 8;
                box.Controls.Add(sp);
                box.Controls.Add(items[i]);
            }
            box.Controls.Add(intro);
            page.Controls.Add(box);
        }

        private void SetStatus(string msg, bool isError)
        {
            if (this.IsDisposed)
            {
                return;
            }
            if (this.InvokeRequired)
            {
                this.BeginInvoke(new Action(delegate { SetStatus(msg, isError); }));
                return;
            }
            _lblStatusLine.ForeColor = isError ? Crimson : Muted;
            _lblStatusLine.Text = (isError ? "⚠️ " : "● ") + msg;
        }

        private static string GetStr(Dictionary<string, object> d, string key, string fallback)
        {
            if (d == null)
            {
                return fallback;
            }
            object v;
            if (d.TryGetValue(key, out v) && v != null)
            {
                return Convert.ToString(v);
            }
            return fallback;
        }

        private static int GetInt(Dictionary<string, object> d, string key, int fallback)
        {
            if (d == null)
            {
                return fallback;
            }
            object v;
            if (d.TryGetValue(key, out v) && v != null)
            {
                try
                {
                    return Convert.ToInt32(v);
                }
                catch
                {
                }
            }
            return fallback;
        }

        private static bool GetBool(Dictionary<string, object> d, string key)
        {
            if (d == null)
            {
                return false;
            }
            object v;
            if (d.TryGetValue(key, out v) && v != null)
            {
                try
                {
                    return Convert.ToBoolean(v);
                }
                catch
                {
                }
            }
            return false;
        }

        private void StartInitialLoad()
        {
            Task.Run(delegate
            {
                bool up = LocalEngineHost.EnsureRunning();
                if (!up)
                {
                    SetStatus("未能自动启动本地 Python 引擎，请检查仓库环境", true);
                    return;
                }
                // Switch backend to live SolidWorks mode if SW is running
                Dictionary<string, object> modeReq = new Dictionary<string, object>();
                modeReq["mode"] = "live";
                modeReq["allow_launch"] = false;
                LocalEngineHost.RequestJson("POST", "/api/set_mode", modeReq, 8000);

                Dictionary<string, object> st = LocalEngineHost.RequestJson("GET", "/api/status", null, 8000);
                Dictionary<string, object> coach = LocalEngineHost.RequestJson("GET", "/api/coach_init", null, 8000);

                if (!this.IsDisposed)
                {
                    this.BeginInvoke(new Action(delegate
                    {
                        PopulateStaticCatalogs(st, coach);
                    }));
                }
                TriggerRefreshReport(false);
            });
        }

        private void PopulateStaticCatalogs(Dictionary<string, object> st, Dictionary<string, object> coach)
        {
            if (st != null && st.ContainsKey("materials") && st["materials"] is ArrayList)
            {
                _materialsList = (ArrayList)st["materials"];
                _cboMaterials.Items.Clear();
                foreach (object item in _materialsList)
                {
                    Dictionary<string, object> m = item as Dictionary<string, object>;
                    if (m != null)
                    {
                        _cboMaterials.Items.Add(GetStr(m, "label", "") + " (" + GetStr(m, "density_g_cm3", "") + " g/cm³)");
                    }
                }
                if (_cboMaterials.Items.Count > 0)
                {
                    _cboMaterials.SelectedIndex = 0;
                }
            }

            if (coach != null && GetBool(coach, "ok"))
            {
                _cboPresets.Items.Clear();
                if (coach.ContainsKey("templates") && coach["templates"] is ArrayList)
                {
                    _templatesList = (ArrayList)coach["templates"];
                    foreach (object tObj in _templatesList)
                    {
                        Dictionary<string, object> t = tObj as Dictionary<string, object>;
                        if (t != null)
                        {
                            _cboPresets.Items.Add("[新建基体] " + GetStr(t, "label", ""));
                        }
                    }
                }
                if (coach.ContainsKey("incremental_templates") && coach["incremental_templates"] is ArrayList)
                {
                    _incTemplatesList = (ArrayList)coach["incremental_templates"];
                    foreach (object tObj in _incTemplatesList)
                    {
                        Dictionary<string, object> t = tObj as Dictionary<string, object>;
                        if (t != null)
                        {
                            _cboPresets.Items.Add("[叠加下步] " + GetStr(t, "label", "").Replace("第2步示例：", ""));
                        }
                    }
                }
                if (_cboPresets.Items.Count > 0 && _templatesList.Count < _cboPresets.Items.Count)
                {
                    // Default highlight first incremental example so user can test Step 2 right away
                    _cboPresets.SelectedIndex = _templatesList.Count;
                }
                else if (_cboPresets.Items.Count > 0)
                {
                    _cboPresets.SelectedIndex = 0;
                }

                if (coach.ContainsKey("default_recipe") && coach["default_recipe"] is Dictionary<string, object>)
                {
                    RenderRecipeToBox((Dictionary<string, object>)coach["default_recipe"]);
                }

                if (coach.ContainsKey("features") && coach["features"] is ArrayList)
                {
                    _allFeatures = (ArrayList)coach["features"];
                    FilterFeaturesLocal();
                }

                if (coach.ContainsKey("fasteners") && coach["fasteners"] is ArrayList)
                {
                    ArrayList fasts = (ArrayList)coach["fasteners"];
                    _gridFasteners.Columns.Clear();
                    _gridFasteners.Columns.Add("sz", "规格");
                    _gridFasteners.Columns.Add("cnc", "CNC孔");
                    _gridFasteners.Columns.Add("fdm", "打印孔");
                    _gridFasteners.Columns.Add("cb", "沉头Ø×深");
                    _gridFasteners.Columns.Add("ins", "热熔螺母");
                    _gridFasteners.Rows.Clear();
                    foreach (object fObj in fasts)
                    {
                        Dictionary<string, object> f = fObj as Dictionary<string, object>;
                        if (f != null)
                        {
                            _gridFasteners.Rows.Add(
                                GetStr(f, "size", ""),
                                "Ø" + GetStr(f, "cnc_through", ""),
                                "Ø" + GetStr(f, "fdm_through", ""),
                                GetStr(f, "cbore_d", "") + "×" + GetStr(f, "cbore_h", ""),
                                "Ø" + GetStr(f, "heat_insert_d", "")
                            );
                        }
                    }
                }
            }
        }

        private void OnPresetSelected(object sender, EventArgs e)
        {
            int idx = _cboPresets.SelectedIndex;
            if (idx < 0)
            {
                return;
            }
            if (idx < _templatesList.Count)
            {
                Dictionary<string, object> t = _templatesList[idx] as Dictionary<string, object>;
                if (t != null)
                {
                    _txtRecipePrompt.Text = GetStr(t, "prompt", "");
                    RequestRecipeSteps(false);
                }
            }
            else
            {
                int incIdx = idx - _templatesList.Count;
                if (incIdx >= 0 && incIdx < _incTemplatesList.Count)
                {
                    Dictionary<string, object> t = _incTemplatesList[incIdx] as Dictionary<string, object>;
                    if (t != null)
                    {
                        _txtRecipePrompt.Text = GetStr(t, "prompt", "");
                        RequestRecipeSteps(true);
                    }
                }
            }
        }

        private void RequestRecipeSteps(bool forceIncremental)
        {
            string desc = (_txtRecipePrompt.Text ?? "").Trim();
            if (desc.Length == 0)
            {
                return;
            }
            bool isInc = forceIncremental || desc.Contains("当前模型") || desc.Contains("在上面") || desc.Contains("在中间") || desc.Contains("切掉") || desc.Contains("圆角") || desc.Contains("倒角") || desc.Contains("抽壳") || desc.Contains("掏空");
            SetStatus(isInc ? "正在生成在当前模型上继续叠加的分步教程..." : "正在按机械制图黄金顺序生成建模步骤...", false);
            Task.Run(delegate
            {
                Dictionary<string, object> body = new Dictionary<string, object>();
                body["description"] = desc;
                body["incremental"] = isInc;
                Dictionary<string, object> res = LocalEngineHost.RequestJson("POST", "/api/recipe", body, 10000);
                if (!this.IsDisposed)
                {
                    this.BeginInvoke(new Action(delegate
                    {
                        if (GetBool(res, "ok") && res.ContainsKey("recipe") && res["recipe"] is Dictionary<string, object>)
                        {
                            RenderRecipeToBox((Dictionary<string, object>)res["recipe"]);
                            SetStatus(isInc ? "叠加步骤已就绪（点『+ 叠加此步』直接画在当前零件上）" : "建模步骤已生成（点『⚡ 新建画出』创建新零件）", false);
                        }
                        else
                        {
                            SetStatus(GetStr(res, "error", "步骤生成失败"), true);
                        }
                    }));
                }
            });
        }

        private void RenderRecipeToBox(Dictionary<string, object> rec)
        {
            _currentBuilderCfg = rec.ContainsKey("live_builder") ? (rec["live_builder"] as Dictionary<string, object>) : null;
            _btnBuildLive.Enabled = true;

            StringBuilder sb = new StringBuilder();
            if (rec.ContainsKey("order_tips") && rec["order_tips"] is ArrayList)
            {
                ArrayList tips = (ArrayList)rec["order_tips"];
                if (tips.Count > 0)
                {
                    sb.AppendLine("【防翻车顺序提醒】");
                    foreach (object w in tips)
                    {
                        sb.AppendLine("• " + Convert.ToString(w));
                    }
                    sb.AppendLine(new string('─', 28));
                }
            }

            if (rec.ContainsKey("steps") && rec["steps"] is ArrayList)
            {
                ArrayList steps = (ArrayList)rec["steps"];
                foreach (object sObj in steps)
                {
                    Dictionary<string, object> s = sObj as Dictionary<string, object>;
                    if (s == null)
                    {
                        continue;
                    }
                    sb.AppendLine(string.Format("■ 第 {0} 步 [{1}] {2}", GetInt(s, "step", 1), GetStr(s, "phase", ""), GetStr(s, "title", "")));
                    sb.AppendLine("  【菜单】" + GetStr(s, "menu", ""));
                    sb.AppendLine("  【快捷】" + GetStr(s, "shortcut", ""));
                    sb.AppendLine("  " + GetStr(s, "detail", "").Replace("\n", "\n  "));
                    sb.AppendLine();
                }
            }
            _rtbRecipeSteps.Text = sb.ToString();
        }

        private void BuildParametricInSw()
        {
            string desc = (_txtRecipePrompt.Text ?? "").Trim();
            if (desc.Length == 0)
            {
                SetStatus("请先输入想画的几何体或零件描述", true);
                return;
            }
            SetStatus("正在实时解析描述并在 SolidWorks 中自动绘制三维模型...", false);
            Task.Run(delegate
            {
                // Always parse the latest textbox prompt first so typing "画一个半径30的球" and clicking "⚡ 自动画出" works in 1 click!
                Dictionary<string, object> recReq = new Dictionary<string, object>();
                recReq["description"] = desc;
                Dictionary<string, object> recRes = LocalEngineHost.RequestJson("POST", "/api/recipe", recReq, 10000);
                Dictionary<string, object> builderCfg = null;
                if (GetBool(recRes, "ok") && recRes.ContainsKey("recipe") && recRes["recipe"] is Dictionary<string, object>)
                {
                    Dictionary<string, object> rec = (Dictionary<string, object>)recRes["recipe"];
                    builderCfg = rec.ContainsKey("live_builder") ? (rec["live_builder"] as Dictionary<string, object>) : null;
                    if (!this.IsDisposed)
                    {
                        this.BeginInvoke(new Action(delegate { RenderRecipeToBox(rec); }));
                    }
                }
                if (builderCfg == null)
                {
                    SetStatus("该描述暂不支持自动生成，请参考上方步骤手动绘制", true);
                    return;
                }

                Dictionary<string, object> body = new Dictionary<string, object>();
                body["builder"] = builderCfg;
                body["target"] = "live";
                Dictionary<string, object> res = LocalEngineHost.RequestJson("POST", "/api/build_recipe_part", body, 45000);
                if (GetBool(res, "ok"))
                {
                    SetStatus(GetStr(res, "message", "自动建模完成！"), false);
                    TriggerRefreshReport(false);
                }
                else
                {
                    SetStatus(GetStr(res, "error", "自动建模失败"), true);
                }
            });
        }

        private void AppendStepInSw()
        {
            string desc = (_txtRecipePrompt.Text ?? "").Trim();
            if (desc.Length == 0)
            {
                SetStatus("请先输入要在当前模型上继续画的特征描述", true);
                return;
            }
            SetStatus("正在当前打开的零件上继续叠加下一步特征...", false);
            Task.Run(delegate
            {
                Dictionary<string, object> body = new Dictionary<string, object>();
                body["description"] = desc;
                body["target"] = "live";
                Dictionary<string, object> res = LocalEngineHost.RequestJson("POST", "/api/append_feature", body, 45000);
                if (GetBool(res, "ok"))
                {
                    if (res.ContainsKey("recipe") && res["recipe"] is Dictionary<string, object> && !this.IsDisposed)
                    {
                        Dictionary<string, object> rec = (Dictionary<string, object>)res["recipe"];
                        this.BeginInvoke(new Action(delegate { RenderRecipeToBox(rec); }));
                    }
                    SetStatus(GetStr(res, "message", "已在当前模型上叠加特征！"), false);
                    TriggerRefreshReport(false);
                }
                else
                {
                    SetStatus(GetStr(res, "error", "叠加特征失败"), true);
                }
            });
        }

        private void UndoLastStepInSw()
        {
            SetStatus("正在从当前模型撤销上一步特征...", false);
            Task.Run(delegate
            {
                Dictionary<string, object> body = new Dictionary<string, object>();
                body["target"] = "live";
                Dictionary<string, object> res = LocalEngineHost.RequestJson("POST", "/api/undo_last_feature", body, 20000);
                if (GetBool(res, "ok"))
                {
                    SetStatus(GetStr(res, "message", "已撤销上一步特征"), false);
                    TriggerRefreshReport(false);
                }
                else
                {
                    SetStatus(GetStr(res, "error", "撤销失败"), true);
                }
            });
        }

        private void FilterFeaturesLocal()
        {
            string q = (_txtFeatSearch.Text ?? "").Trim().ToLowerInvariant();
            StringBuilder sb = new StringBuilder();
            int shown = 0;
            foreach (object fObj in _allFeatures)
            {
                Dictionary<string, object> it = fObj as Dictionary<string, object>;
                if (it == null)
                {
                    continue;
                }
                string hay = (GetStr(it, "name", "") + " " + GetStr(it, "aliases", "") + " " + GetStr(it, "menu_path", "") + " " + GetStr(it, "shortcut", "") + " " + GetStr(it, "summary", "")).ToLowerInvariant();
                if (q.Length > 0 && !hay.Contains(q))
                {
                    continue;
                }
                shown++;
                sb.AppendLine("◆ " + GetStr(it, "name", "") + "  [" + GetStr(it, "shortcut", "") + "]");
                sb.AppendLine("  【位置】" + GetStr(it, "menu_path", ""));
                sb.AppendLine("  " + GetStr(it, "summary", ""));
                sb.AppendLine("  ★ 技巧：" + GetStr(it, "tip", ""));
                sb.AppendLine(new string('─', 26));
            }
            if (shown == 0)
            {
                sb.AppendLine("未找到匹配功能，试试搜：掏空 / 打孔 / 歪了 / 合并 / 居中 / F9");
            }
            _rtbFeatResults.Text = sb.ToString();
        }

        public void TriggerRefreshReport(bool switchToLiveFirst)
        {
            if (_busyRefreshing)
            {
                return;
            }
            _busyRefreshing = true;
            SetStatus("正在读取当前 SolidWorks 模型健康度...", false);
            Task.Run(delegate
            {
                try
                {
                    if (switchToLiveFirst)
                    {
                        Dictionary<string, object> mReq = new Dictionary<string, object>();
                        mReq["mode"] = "live";
                        mReq["allow_launch"] = false;
                        LocalEngineHost.RequestJson("POST", "/api/set_mode", mReq, 8000);
                    }
                    Dictionary<string, object> res = LocalEngineHost.RequestJson("GET", "/api/report", null, 30000);
                    if (!this.IsDisposed)
                    {
                        this.BeginInvoke(new Action(delegate
                        {
                            RenderReportUI(res);
                        }));
                    }
                }
                finally
                {
                    _busyRefreshing = false;
                }
            });
        }

        private void RenderReportUI(Dictionary<string, object> res)
        {
            if (!GetBool(res, "ok") || !res.ContainsKey("report"))
            {
                SetStatus(GetStr(res, "error", "读取模型失败"), true);
                return;
            }
            string mode = GetStr(res, "mode", "demo");
            Dictionary<string, object> rep = res["report"] as Dictionary<string, object>;
            if (rep == null)
            {
                return;
            }
            string docTitle = GetStr(rep, "doc_title", "未打开模型");
            int score = GetInt(rep, "score", 100);
            _lblDocName.Text = (mode == "live" ? "" : "[示例] ") + docTitle;
            _lblScoreBadge.Text = string.Format("健康 {0}/100", score);
            _lblScoreBadge.ForeColor = score >= 88 ? Color.FromArgb(52, 211, 153) : (score >= 68 ? Color.FromArgb(251, 191, 36) : Color.FromArgb(248, 113, 113));

            _componentsList = (rep.ContainsKey("components") && rep["components"] is ArrayList) ? (ArrayList)rep["components"] : new ArrayList();
            ArrayList issues = (rep.ContainsKey("issues") && rep["issues"] is ArrayList) ? (ArrayList)rep["issues"] : new ArrayList();

            _pnlIssuesList.SuspendLayout();
            _pnlIssuesList.Controls.Clear();

            if (issues.Count == 0)
            {
                Label okLbl = new Label();
                okLbl.Text = "✓ 当前模型未检出任何扣分项！\n草图约束、单位制与属性均符合规范。";
                okLbl.ForeColor = Emerald;
                okLbl.Font = new Font("Microsoft YaHei UI", 9F, FontStyle.Bold);
                okLbl.Dock = DockStyle.Top;
                okLbl.Height = 64;
                okLbl.TextAlign = ContentAlignment.MiddleCenter;
                _pnlIssuesList.Controls.Add(okLbl);
            }
            else
            {
                for (int i = issues.Count - 1; i >= 0; i--)
                {
                    Dictionary<string, object> it = issues[i] as Dictionary<string, object>;
                    if (it == null)
                    {
                        continue;
                    }
                    Panel card = BuildIssueCard(it);
                    Panel sep = new Panel();
                    sep.Dock = DockStyle.Top;
                    sep.Height = 6;
                    _pnlIssuesList.Controls.Add(sep);
                    _pnlIssuesList.Controls.Add(card);
                }
            }
            _pnlIssuesList.ResumeLayout();
            SetStatus(string.Format("已同步 ({0}) · 零件 {1} 种 · 待处理 {2} 项", mode == "live" ? "实机直连" : "离线示例", _componentsList.Count, issues.Count), false);
        }

        private Panel BuildIssueCard(Dictionary<string, object> it)
        {
            string sev = GetStr(it, "severity", "warning");
            string fileName = GetStr(it, "file_name", "");
            string filePath = GetStr(it, "file_path", "");
            string partId = GetStr(it, "part_id", "");
            string featName = GetStr(it, "feature_name", "");
            string detail = GetStr(it, "detail", "");
            string how = GetStr(it, "how", "");
            string autoFix = GetStr(it, "auto_fix", "");

            Panel card = new Panel();
            card.Dock = DockStyle.Top;
            card.BackColor = (sev == "error") ? Color.FromArgb(254, 242, 242) : OrangeSoft;
            card.Padding = new Padding(8, 6, 8, 6);
            card.Height = 108;

            Label title = new Label();
            string tag = (sev == "error") ? "[错误] " : (sev == "warning" ? "[警告] " : "[提示] ");
            title.Text = tag + fileName + " — " + detail;
            title.ForeColor = (sev == "error") ? Crimson : Graphite;
            title.Font = new Font("Microsoft YaHei UI", 8.5F, FontStyle.Bold);
            title.Dock = DockStyle.Top;
            title.Height = 32;

            Label guide = new Label();
            guide.Text = how.Replace("\n", " ");
            guide.ForeColor = Color.FromArgb(51, 65, 85);
            guide.Font = new Font("Microsoft YaHei UI", 8F, FontStyle.Regular);
            guide.Dock = DockStyle.Fill;
            guide.AutoEllipsis = true;

            FlowLayoutPanel actions = new FlowLayoutPanel();
            actions.Dock = DockStyle.Bottom;
            actions.Height = 26;
            actions.WrapContents = false;

            Button btnLoc = MakeBtn("▶ 定位高亮", Graphite, Color.White, 23);
            btnLoc.Width = 92;
            btnLoc.Font = new Font("Microsoft YaHei UI", 8F, FontStyle.Bold);
            btnLoc.Click += delegate
            {
                Task.Run(delegate
                {
                    Dictionary<string, object> b = new Dictionary<string, object>();
                    b["file_path"] = filePath;
                    b["feature_name"] = featName;
                    Dictionary<string, object> r = LocalEngineHost.RequestJson("POST", "/api/locate", b, 10000);
                    SetStatus(GetStr(r, "message", "已定位"), !GetBool(r, "ok"));
                });
            };
            actions.Controls.Add(btnLoc);

            if (autoFix == "fix_mmgs")
            {
                Button btnMm = MakeBtn("⚡ 改毫米MMGS", Emerald, Color.White, 23);
                btnMm.Width = 106;
                btnMm.Font = new Font("Microsoft YaHei UI", 8F, FontStyle.Bold);
                btnMm.Click += delegate
                {
                    Task.Run(delegate
                    {
                        Dictionary<string, object> b = new Dictionary<string, object>();
                        b["part_id"] = partId;
                        b["file_path"] = filePath;
                        Dictionary<string, object> r = LocalEngineHost.RequestJson("POST", "/api/fix_mmgs", b, 10000);
                        SetStatus(GetStr(r, "message", "已切换毫米单位"), !GetBool(r, "ok"));
                        TriggerRefreshReport(false);
                    });
                };
                actions.Controls.Add(btnMm);
            }

            card.Controls.Add(guide);
            card.Controls.Add(actions);
            card.Controls.Add(title);
            return card;
        }

        private void RunOneClickFeatureTreeCleanup()
        {
            SetStatus("正在扫描特征树默认名与闲置废草图...", false);
            Task.Run(delegate
            {
                string fp = "";
                string pid = "";
                if (_componentsList.Count > 0)
                {
                    Dictionary<string, object> c0 = _componentsList[0] as Dictionary<string, object>;
                    fp = GetStr(c0, "file_path", "");
                    pid = GetStr(c0, "id", "");
                }
                string q = string.Format("/api/feature_tree?part_id={0}&file_path={1}", Uri.EscapeDataString(pid), Uri.EscapeDataString(fp));
                Dictionary<string, object> trRes = LocalEngineHost.RequestJson("GET", q, null, 20000);
                if (!GetBool(trRes, "ok") || !trRes.ContainsKey("tree"))
                {
                    SetStatus(GetStr(trRes, "error", "读取特征树失败"), true);
                    return;
                }
                Dictionary<string, object> tree = trRes["tree"] as Dictionary<string, object>;
                ArrayList feats = (tree != null && tree.ContainsKey("features")) ? (tree["features"] as ArrayList) : new ArrayList();
                Dictionary<string, string> renames = new Dictionary<string, string>();
                List<string> dels = new List<string>();
                foreach (object fObj in feats)
                {
                    Dictionary<string, object> f = fObj as Dictionary<string, object>;
                    if (f == null)
                    {
                        continue;
                    }
                    if (GetBool(f, "is_orphan_sketch"))
                    {
                        dels.Add(GetStr(f, "name", ""));
                    }
                    else if (GetBool(f, "is_default_name"))
                    {
                        string oldNm = GetStr(f, "name", "");
                        string sugNm = GetStr(f, "suggested_name", "");
                        if (oldNm.Length > 0 && sugNm.Length > 0 && oldNm != sugNm)
                        {
                            renames[oldNm] = sugNm;
                        }
                    }
                }
                if (renames.Count == 0 && dels.Count == 0)
                {
                    SetStatus("当前零件特征树已非常整洁（无默认流水名、无闲置废草图）！", false);
                    return;
                }
                Dictionary<string, object> applyBody = new Dictionary<string, object>();
                applyBody["part_id"] = GetStr(tree, "part_id", pid);
                applyBody["file_path"] = GetStr(tree, "file_path", fp);
                applyBody["renames"] = renames;
                applyBody["delete_sketches"] = dels;
                Dictionary<string, object> apRes = LocalEngineHost.RequestJson("POST", "/api/feature_tree_apply", applyBody, 25000);
                SetStatus(GetStr(apRes, "message", "特征树整理完成"), !GetBool(apRes, "ok"));
                TriggerRefreshReport(false);
            });
        }

        private void ApplyQuickMaterial()
        {
            int idx = _cboMaterials.SelectedIndex;
            if (idx < 0 || idx >= _materialsList.Count || _componentsList.Count == 0)
            {
                return;
            }
            Dictionary<string, object> mat = _materialsList[idx] as Dictionary<string, object>;
            Dictionary<string, object> comp = _componentsList[0] as Dictionary<string, object>;
            string matId = GetStr(mat, "id", "");
            string pid = GetStr(comp, "id", "");
            string fp = GetStr(comp, "file_path", "");
            SetStatus("正在向当前零件写入材质与密度...", false);
            Task.Run(delegate
            {
                Dictionary<string, object> b = new Dictionary<string, object>();
                b["part_id"] = pid;
                b["file_path"] = fp;
                b["material_id"] = matId;
                Dictionary<string, object> r = LocalEngineHost.RequestJson("POST", "/api/assign_material", b, 15000);
                SetStatus(GetStr(r, "message", "材质已更新"), !GetBool(r, "ok"));
                TriggerRefreshReport(false);
            });
        }

        private void RunDeliverableAction(string kind)
        {
            SetStatus("正在生成工程文件，请稍候...", false);
            Task.Run(delegate
            {
                string exportsDir = Path.Combine(LocalEngineHost.GetRepoRoot(), "exports");
                Directory.CreateDirectory(exportsDir);
                try
                {
                    if (kind == "bom")
                    {
                        byte[] xlsx = LocalEngineHost.DownloadBytes("/api/bom.xlsx", 25000);
                        string outXlsx = Path.Combine(exportsDir, "Rockbell_BOM_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".xlsx");
                        File.WriteAllBytes(outXlsx, xlsx);
                        ShowExportDone("已生成 Excel BOM 表：\n" + Path.GetFileName(outXlsx), outXlsx);
                        return;
                    }
                    string apiPath = "/api/export_spec_poster";
                    if (kind == "views") apiPath = "/api/export_four_views";
                    else if (kind == "homework") apiPath = "/api/export_homework_zip";
                    else if (kind == "release") apiPath = "/api/export_release_zip";

                    Dictionary<string, object> r = LocalEngineHost.RequestJson("POST", apiPath, new Dictionary<string, object>(), 60000);
                    if (!GetBool(r, "ok"))
                    {
                        SetStatus(GetStr(r, "error", "导出失败"), true);
                        return;
                    }
                    string fileName = GetStr(r, "file_name", GetStr(r, "zip_name", ""));
                    string targetPath = exportsDir;
                    if (kind == "poster" && fileName.Length > 0)
                    {
                        targetPath = Path.Combine(exportsDir, "posters", fileName);
                    }
                    else if (fileName.Length > 0)
                    {
                        targetPath = Path.Combine(exportsDir, fileName);
                    }
                    ShowExportDone("✅ 已生成：\n" + (fileName.Length > 0 ? fileName : exportsDir), targetPath);
                }
                catch (Exception ex)
                {
                    SetStatus("导出异常：" + ex.Message, true);
                }
            });
        }

        private void ShowExportDone(string msg, string fileOrDir)
        {
            SetStatus("文件已输出至 exports 目录", false);
            if (!this.IsDisposed)
            {
                this.BeginInvoke(new Action(delegate
                {
                    _lblExportFeedback.Text = msg;
                }));
            }
            try
            {
                if (File.Exists(fileOrDir))
                {
                    if (fileOrDir.EndsWith(".png", StringComparison.OrdinalIgnoreCase))
                    {
                        Process.Start(fileOrDir);
                    }
                    else
                    {
                        Process.Start("explorer.exe", "/select,\"" + fileOrDir + "\"");
                    }
                }
                else if (Directory.Exists(fileOrDir))
                {
                    Process.Start("explorer.exe", "\"" + fileOrDir + "\"");
                }
            }
            catch
            {
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && _docWatchTimer != null)
            {
                _docWatchTimer.Stop();
                _docWatchTimer.Dispose();
                _docWatchTimer = null;
            }
            base.Dispose(disposing);
        }
    }

    [ComVisible(true)]
    [Guid("CF94E7B2-5C41-4A9E-B832-7F16C2026D44")]
    [ProgId("Rockbell.SwTaskpaneAddin4")]
    [ClassInterface(ClassInterfaceType.None)]
    public class RockbellSwAddin : ISwAddin
    {
        public const string AddinGuid = "{CF94E7B2-5C41-4A9E-B832-7F16C2026D44}";
        private object _swApp;
        private object _taskpaneView;
        private RockbellTaskpaneUI _uiControl;

        public bool ConnectToSW(object ThisSW, int Cookie)
        {
            try
            {
                _swApp = ThisSW;
                try
                {
                    ComUtil.Inv(_swApp, "SetAddinCallbackInfo2", 0L, this, Cookie);
                }
                catch
                {
                }

                string iconBmp = LocalEngineHost.EnsureTabIconBmp();
                _taskpaneView = ComUtil.Inv(_swApp, "CreateTaskpaneView2", iconBmp, "Rockbell Studio · 离线建模助手与发厂台");
                if (_taskpaneView != null)
                {
                    object hosted = null;
                    try
                    {
                        hosted = ComUtil.Inv(_taskpaneView, "AddControl", "Rockbell.TaskpaneUI4", "");
                    }
                    catch
                    {
                        hosted = null;
                    }
                    _uiControl = hosted as RockbellTaskpaneUI;
                    if (_uiControl == null)
                    {
                        _uiControl = new RockbellTaskpaneUI();
                        _uiControl.CreateControl();
                        ComUtil.Inv(_taskpaneView, "DisplayWindowFromHandlex64", _uiControl.Handle.ToInt64());
                    }
                    _uiControl.AttachSwApp(_swApp);
                    try
                    {
                        ComUtil.Inv(_taskpaneView, "ShowView");
                    }
                    catch
                    {
                    }
                }
                return true;
            }
            catch
            {
                return false;
            }
        }

        public bool DisconnectFromSW()
        {
            try
            {
                if (_taskpaneView != null)
                {
                    ComUtil.Inv(_taskpaneView, "DeleteView");
                    Marshal.ReleaseComObject(_taskpaneView);
                    _taskpaneView = null;
                }
            }
            catch
            {
            }
            if (_uiControl != null)
            {
                try
                {
                    _uiControl.Dispose();
                }
                catch
                {
                }
                _uiControl = null;
            }
            if (_swApp != null)
            {
                try
                {
                    Marshal.ReleaseComObject(_swApp);
                }
                catch
                {
                }
                _swApp = null;
            }
            LocalEngineHost.ShutdownIfOwned();
            return true;
        }
    }
}
