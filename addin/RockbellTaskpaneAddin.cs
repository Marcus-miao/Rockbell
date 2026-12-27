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

        public static void OpenFullStudioWindow(string hashTab = "")
        {
            EnsureRunning();
            string url = BaseUrl + "/" + (string.IsNullOrEmpty(hashTab) ? "" : ("#" + hashTab));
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
    [Guid("3CF7F312-91F0-4E77-8C13-53F290C11088")]
    [ProgId("Rockbell.TaskpaneUI7")]
    public class RockbellTaskpaneUI : UserControl
    {
        private static readonly Color BgCanvas = Color.FromArgb(243, 244, 246);
        private static readonly Color BgCard = Color.White;
        private static readonly Color Graphite = Color.FromArgb(17, 24, 39);
        private static readonly Color Orange = Color.FromArgb(234, 88, 12);
        private static readonly Color OrangeSoft = Color.FromArgb(255, 247, 237);
        private static readonly Color Emerald = Color.FromArgb(5, 150, 105);
        private static readonly Color EmeraldSoft = Color.FromArgb(236, 253, 245);
        private static readonly Color RoyalBlue = Color.FromArgb(29, 78, 216);
        private static readonly Color Crimson = Color.FromArgb(220, 38, 38);
        private static readonly Color CrimsonSoft = Color.FromArgb(254, 242, 242);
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

        // Tab 1: Dual-Input Progressive Modeler (Box 1: New Base | Timeline | Box 2: Next Step | Pinpoint Diag)
        private ComboBox _cboBasePresets;
        private TextBox _txtBasePrompt;
        private Button _btnBuildLive;
        private Label _lblStepTimeline;
        private Label _lblNextStageHdr;
        private ComboBox _cboNextPresets;
        private TextBox _txtNextPrompt;
        private Button _btnAppendNext;
        private Panel _pnlDiagCard;
        private RichTextBox _rtbRecipeSteps;
        private ArrayList _templatesList = new ArrayList();
        private ArrayList _incTemplatesList = new ArrayList();
        private Dictionary<string, object> _currentBuilderCfg;
        private bool _suppressPresetEvents;

        // Tab 2: Feature Finder & Hole Chart
        private TextBox _txtFeatSearch;
        private RichTextBox _rtbFeatResults;
        private DataGridView _gridFasteners;
        private ArrayList _allFeatures = new ArrayList();

        // Tab 3: Audit, Material & Feature Tree Cleanup
        private Panel _pnlAuditToolsCard;
        private Button _btnCleanTree;
        private Panel _spCleanTree;
        private TableLayoutPanel _quickAsmRamRow;
        private Button _btnAsmDoc;
        private Button _btnFreeRam;
        private Panel _spQuickMat;
        private Label _lblMat;
        private Panel _matRow;
        private ComboBox _cboMaterials;
        private Panel _pnlIssuesList;
        private ArrayList _materialsList = new ArrayList();
        private ArrayList _componentsList = new ArrayList();

        // Tab 4: 1-Click Deliverables & Dynamic Modular Controls
        private Panel _pnlExportBox;
        private Label _lblExportIntro;
        private Label _lblExportFeedback;
        private Button _bViewer3d;
        private Button _bFlatStl;
        private Button _bSnap;
        private Button _bPoster;
        private Button _bViews;
        private Button _bBom;
        private Button _bHw;
        private Button _bRel;
        private Button _bFullStudio;

        // Modular Tabs & Dynamic Component Visibility
        private TabControl _tabs;
        private TabPage _tabRecipe;
        private TabPage _tabFinder;
        private TabPage _tabAudit;
        private TabPage _tabExport;
        private HashSet<string> _enabledMods = new HashSet<string>(new string[] {
            "recipe", "finder", "tree", "poster", "audit", "bom", "export", "viewer3d", "asmdoctor", "guard"
        });
        private string _enabledSignature = "";
        private bool _coachCatalogLoaded;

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
            hdrBtns.ColumnCount = 3;
            hdrBtns.RowCount = 1;
            hdrBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 37F));
            hdrBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 28F));
            hdrBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 35F));
            hdrBtns.Margin = new Padding(0);

            Button btnScan = MakeBtn("↻ 扫描", Orange, Color.White, 27);
            btnScan.Dock = DockStyle.Fill;
            btnScan.Margin = new Padding(0, 1, 2, 1);
            btnScan.Click += delegate { TriggerRefreshReport(true); };

            Button btnMods = MakeBtn("⚙ 模块", Color.FromArgb(31, 41, 55), Color.FromArgb(253, 186, 116), 27);
            btnMods.Dock = DockStyle.Fill;
            btnMods.Margin = new Padding(2, 1, 2, 1);
            btnMods.FlatAppearance.BorderSize = 1;
            btnMods.FlatAppearance.BorderColor = Color.FromArgb(75, 85, 99);
            btnMods.Click += delegate { OpenModuleSelectorDialog(); };

            Button btnFull = MakeBtn("↗ 大屏台", Color.FromArgb(31, 41, 55), Color.White, 27);
            btnFull.Dock = DockStyle.Fill;
            btnFull.Margin = new Padding(2, 1, 0, 1);
            btnFull.FlatAppearance.BorderSize = 1;
            btnFull.FlatAppearance.BorderColor = Color.FromArgb(75, 85, 99);
            btnFull.Click += delegate { LocalEngineHost.OpenFullStudioWindow(); };

            hdrBtns.Controls.Add(btnScan, 0, 0);
            hdrBtns.Controls.Add(btnMods, 1, 0);
            hdrBtns.Controls.Add(btnFull, 2, 0);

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

            // Main Modular Tab Control (auto-filtered by user's selected modules)
            _tabs = new TabControl();
            _tabs.Dock = DockStyle.Fill;
            _tabs.Font = new Font("Microsoft YaHei UI", 8.6F, FontStyle.Bold);

            _tabRecipe = new TabPage("建模步骤");
            _tabFinder = new TabPage("秒找/孔径");
            _tabAudit = new TabPage("体检/扫除");
            _tabExport = new TabPage("一键出图");

            BuildRecipeTab(_tabRecipe);
            BuildFinderTab(_tabFinder);
            BuildAuditTab(_tabAudit);
            BuildExportTab(_tabExport);

            RebuildVisibleTabsAndTools();

            this.Controls.Add(_tabs);
            this.Controls.Add(_lblStatusLine);
            this.Controls.Add(hdr);
        }

        private bool IsMod(string id)
        {
            return _enabledMods.Contains(id);
        }

        private void ApplyModulesFromPayload(Dictionary<string, object> modObj)
        {
            if (modObj == null || !modObj.ContainsKey("enabled_modules") || !(modObj["enabled_modules"] is ArrayList))
            {
                return;
            }
            ArrayList arr = (ArrayList)modObj["enabled_modules"];
            List<string> nextList = new List<string>();
            foreach (object item in arr)
            {
                string s = Convert.ToString(item ?? "").Trim().ToLowerInvariant();
                if (s.Length > 0)
                {
                    nextList.Add(s);
                }
            }
            if (nextList.Count == 0)
            {
                return;
            }
            string sig = string.Join(",", nextList.ToArray());
            if (sig == _enabledSignature)
            {
                return;
            }
            _enabledSignature = sig;
            _enabledMods = new HashSet<string>(nextList);
            RebuildVisibleTabsAndTools();
        }

        private void RebuildVisibleTabsAndTools()
        {
            if (_tabs == null)
            {
                return;
            }
            TabPage prevSelected = _tabs.SelectedTab;

            // 1. Sub-controls inside _tabAudit
            bool hasTree = IsMod("tree");
            bool hasAsm = IsMod("asmdoctor");
            bool hasGuard = IsMod("guard");
            bool hasPoster = IsMod("poster");
            bool hasAudit = IsMod("audit");
            bool hasMat = hasPoster || hasAudit;
            bool hasQuickRow = hasAsm || hasGuard;

            if (_btnCleanTree != null) _btnCleanTree.Visible = hasTree;
            if (_spCleanTree != null) _spCleanTree.Visible = hasTree && (hasQuickRow || hasMat);
            if (_quickAsmRamRow != null)
            {
                _quickAsmRamRow.Visible = hasQuickRow;
                if (_btnAsmDoc != null) _btnAsmDoc.Visible = hasAsm;
                if (_btnFreeRam != null) _btnFreeRam.Visible = hasGuard;
                _quickAsmRamRow.ColumnStyles[0].Width = hasAsm ? (hasGuard ? 54F : 100F) : 0F;
                _quickAsmRamRow.ColumnStyles[1].Width = hasGuard ? (hasAsm ? 46F : 100F) : 0F;
            }
            if (_spQuickMat != null) _spQuickMat.Visible = hasQuickRow && hasMat;
            if (_lblMat != null) _lblMat.Visible = hasMat;
            if (_matRow != null) _matRow.Visible = hasMat;
            if (_pnlIssuesList != null) _pnlIssuesList.Visible = hasAudit;

            if (_pnlAuditToolsCard != null)
            {
                int h = 16;
                if (hasTree) h += 33;
                if (hasQuickRow) h += 33;
                if (hasMat) h += 48;
                _pnlAuditToolsCard.Visible = (hasTree || hasQuickRow || hasMat);
                _pnlAuditToolsCard.Dock = hasAudit ? DockStyle.Top : DockStyle.Fill;
                _pnlAuditToolsCard.Height = h;
            }

            bool showAuditTab = hasAudit || hasTree || hasMat || hasQuickRow;
            if (_tabAudit != null)
            {
                _tabAudit.Text = (hasAudit && hasTree) ? "体检/扫除" : (hasAudit ? "扣分体检" : (hasTree ? "树大扫除" : "快捷工具"));
            }

            // 2. Sub-controls inside _tabExport
            bool showExportTab = RefreshExportButtonsForModules();

            // 3. Filter top-level TabPages cleanly
            List<TabPage> desired = new List<TabPage>();
            if (IsMod("recipe")) desired.Add(_tabRecipe);
            if (IsMod("finder")) desired.Add(_tabFinder);
            if (showAuditTab) desired.Add(_tabAudit);
            if (showExportTab) desired.Add(_tabExport);
            if (desired.Count == 0 && _tabExport != null)
            {
                desired.Add(_tabExport);
            }

            bool sameTabs = (_tabs.TabPages.Count == desired.Count);
            if (sameTabs)
            {
                for (int i = 0; i < desired.Count; i++)
                {
                    if (_tabs.TabPages[i] != desired[i])
                    {
                        sameTabs = false;
                        break;
                    }
                }
            }
            if (!sameTabs)
            {
                _tabs.SuspendLayout();
                _tabs.TabPages.Clear();
                foreach (TabPage tp in desired)
                {
                    _tabs.TabPages.Add(tp);
                }
                if (prevSelected != null && desired.Contains(prevSelected))
                {
                    _tabs.SelectedTab = prevSelected;
                }
                _tabs.ResumeLayout();
            }

            if (!hasAudit && _lblScoreBadge != null)
            {
                _lblScoreBadge.Text = string.Format("已装 {0}/10", _enabledMods.Count);
                _lblScoreBadge.ForeColor = Color.FromArgb(253, 186, 116);
            }
        }

        private bool RefreshExportButtonsForModules()
        {
            if (_pnlExportBox == null)
            {
                return false;
            }
            List<Control> vis = new List<Control>();
            if (IsMod("viewer3d"))
            {
                vis.Add(_bViewer3d);
                vis.Add(_bFlatStl);
            }
            if (IsMod("guard"))
            {
                vis.Add(_bSnap);
            }
            if (IsMod("poster"))
            {
                vis.Add(_bPoster);
                vis.Add(_bViews);
            }
            if (IsMod("bom"))
            {
                vis.Add(_bBom);
            }
            if (IsMod("audit"))
            {
                vis.Add(_bHw);
            }
            if (IsMod("export"))
            {
                vis.Add(_bRel);
            }
            if (IsMod("guard") || IsMod("asmdoctor"))
            {
                _bFullStudio.Text = IsMod("guard") && IsMod("asmdoctor")
                    ? "↗ 打开大屏（批量转图厂 / 干涉医生）"
                    : (IsMod("guard") ? "↗ 打开大屏（文件夹批量转换工厂）" : "↗ 打开大屏（装配干涉雷达 & 配合医生）");
                vis.Add(_bFullStudio);
            }

            _pnlExportBox.SuspendLayout();
            _pnlExportBox.Controls.Clear();
            _pnlExportBox.Controls.Add(_lblExportFeedback);
            for (int i = vis.Count - 1; i >= 0; i--)
            {
                Panel sp = new Panel();
                sp.Dock = DockStyle.Top;
                sp.Height = 8;
                _pnlExportBox.Controls.Add(sp);
                _pnlExportBox.Controls.Add(vis[i]);
            }
            _pnlExportBox.Controls.Add(_lblExportIntro);
            _pnlExportBox.ResumeLayout();
            return vis.Count > 0;
        }

        private void OpenModuleSelectorDialog()
        {
            string[,] modDefs = new string[,] {
                { "recipe",    "01 新手建模 · 口语化建模步骤向导" },
                { "finder",    "01 新手建模 · 功能秒找 & 孔径公差表" },
                { "tree",      "01 新手建模 · 特征树大扫除" },
                { "poster",    "01 新手建模 · 规格海报 & 纯净四视图" },
                { "audit",     "02 体检发厂 · 扣分体检 & 交作业急救包" },
                { "bom",       "02 体检发厂 · BOM 与 Excel 双向同步" },
                { "export",    "02 体检发厂 · 模板命名 & 发厂加工包" },
                { "viewer3d",  "03 展厅守护 · 3D 展厅 & 制造几何热力图" },
                { "asmdoctor", "03 展厅守护 · 装配干涉雷达 & 配合急救" },
                { "guard",     "03 展厅守护 · 防蓝屏内存哨兵 & 批量转图" }
            };

            Form dlg = new Form();
            dlg.Text = "Rockbell 功能模块自选与精简";
            dlg.Size = new Size(420, 495);
            dlg.StartPosition = FormStartPosition.CenterParent;
            dlg.FormBorderStyle = FormBorderStyle.FixedDialog;
            dlg.MaximizeBox = false;
            dlg.MinimizeBox = false;
            dlg.BackColor = BgCanvas;
            dlg.Font = new Font("Microsoft YaHei UI", 8.8F, FontStyle.Regular);

            Label tip = new Label();
            tip.Text = "一键套用预设或单独勾选所需模块（未勾模块不占内存、右侧栏同步精简）：";
            tip.Dock = DockStyle.Top;
            tip.Height = 36;
            tip.Padding = new Padding(10, 8, 10, 2);
            tip.ForeColor = Graphite;

            TableLayoutPanel pRow = new TableLayoutPanel();
            pRow.Dock = DockStyle.Top;
            pRow.Height = 34;
            pRow.ColumnCount = 4;
            pRow.Padding = new Padding(8, 2, 8, 2);
            for (int c = 0; c < 4; c++) pRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 25F));

            Dictionary<string, CheckBox> cbMap = new Dictionary<string, CheckBox>();
            Action<string[]> applyArr = delegate(string[] arr)
            {
                HashSet<string> hs = new HashSet<string>(arr);
                foreach (KeyValuePair<string, CheckBox> kv in cbMap)
                {
                    kv.Value.Checked = hs.Contains(kv.Key);
                }
            };

            Button bp1 = MakeBtn("新手(4)", Color.White, Graphite, 26);
            bp1.Dock = DockStyle.Fill;
            bp1.Click += delegate { applyArr(new string[] { "recipe", "finder", "tree", "audit" }); };

            Button bp2 = MakeBtn("发厂(5)", Color.White, Graphite, 26);
            bp2.Dock = DockStyle.Fill;
            bp2.Click += delegate { applyArr(new string[] { "poster", "audit", "bom", "export", "viewer3d" }); };

            Button bp3 = MakeBtn("守护(4)", Color.White, Graphite, 26);
            bp3.Dock = DockStyle.Fill;
            bp3.Click += delegate { applyArr(new string[] { "audit", "viewer3d", "asmdoctor", "guard" }); };

            Button bp4 = MakeBtn("全选(10)", Color.White, Orange, 26);
            bp4.Dock = DockStyle.Fill;
            bp4.Click += delegate { applyArr(new string[] { "recipe", "finder", "tree", "poster", "audit", "bom", "export", "viewer3d", "asmdoctor", "guard" }); };

            pRow.Controls.Add(bp1, 0, 0);
            pRow.Controls.Add(bp2, 1, 0);
            pRow.Controls.Add(bp3, 2, 0);
            pRow.Controls.Add(bp4, 3, 0);

            Panel listPnl = new Panel();
            listPnl.Dock = DockStyle.Fill;
            listPnl.BackColor = Color.White;
            listPnl.AutoScroll = true;
            listPnl.Padding = new Padding(14, 8, 10, 8);

            for (int i = modDefs.GetLength(0) - 1; i >= 0; i--)
            {
                string id = modDefs[i, 0];
                string lbl = modDefs[i, 1];
                CheckBox cb = new CheckBox();
                cb.Text = lbl;
                cb.Dock = DockStyle.Top;
                cb.Height = 29;
                cb.Checked = IsMod(id);
                cbMap[id] = cb;
                listPnl.Controls.Add(cb);
            }

            Panel ftr = new Panel();
            ftr.Dock = DockStyle.Bottom;
            ftr.Height = 46;
            ftr.Padding = new Padding(10, 7, 10, 7);

            Button btnSave = MakeBtn("✓ 保存并精简面板", Orange, Color.White, 30);
            btnSave.Dock = DockStyle.Right;
            btnSave.Width = 148;
            btnSave.Click += delegate
            {
                ArrayList chosen = new ArrayList();
                for (int i = 0; i < modDefs.GetLength(0); i++)
                {
                    string id = modDefs[i, 0];
                    if (cbMap[id].Checked) chosen.Add(id);
                }
                if (chosen.Count == 0)
                {
                    MessageBox.Show(dlg, "请至少勾选 1 个需要保留的功能模块！", "Rockbell", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
                dlg.Enabled = false;
                Task.Run(delegate
                {
                    Dictionary<string, object> req = new Dictionary<string, object>();
                    req["modules"] = chosen;
                    req["persist"] = true;
                    Dictionary<string, object> resp = LocalEngineHost.RequestJson("POST", "/api/modules", req, 8000);
                    Dictionary<string, object> coach = null;
                    if ((chosen.Contains("recipe") || chosen.Contains("finder")) && !_coachCatalogLoaded)
                    {
                        coach = LocalEngineHost.RequestJson("GET", "/api/coach_init", null, 8000);
                    }
                    if (!this.IsDisposed)
                    {
                        this.BeginInvoke(new Action(delegate
                        {
                            ApplyModulesFromPayload(resp);
                            if (coach != null) PopulateStaticCatalogs(null, coach);
                            SetStatus(GetStr(resp, "message", "模块配置已生效"), !GetBool(resp, "ok"));
                            dlg.Close();
                            TriggerRefreshReport(false);
                        }));
                    }
                });
            };

            Button btnClose = MakeBtn("取消", Color.White, Graphite, 30);
            btnClose.Dock = DockStyle.Right;
            btnClose.Width = 76;
            btnClose.Click += delegate { dlg.Close(); };

            Panel btnGap = new Panel();
            btnGap.Dock = DockStyle.Right;
            btnGap.Width = 8;

            ftr.Controls.Add(btnClose);
            ftr.Controls.Add(btnGap);
            ftr.Controls.Add(btnSave);

            dlg.Controls.Add(listPnl);
            dlg.Controls.Add(pRow);
            dlg.Controls.Add(tip);
            dlg.Controls.Add(ftr);
            dlg.ShowDialog(this);
        }

        private void BuildRecipeTab(TabPage page)
        {
            page.BackColor = BgCanvas;
            page.Padding = new Padding(5);

            // ---------------- STAGE 1 CARD: NEW BASE PART ----------------
            Panel boxBase = new Panel();
            boxBase.Dock = DockStyle.Top;
            boxBase.Height = 128;
            boxBase.BackColor = BgCard;
            boxBase.Padding = new Padding(6, 5, 6, 5);

            Panel baseStripe = new Panel();
            baseStripe.Dock = DockStyle.Left;
            baseStripe.Width = 4;
            baseStripe.BackColor = Orange;

            Panel baseInner = new Panel();
            baseInner.Dock = DockStyle.Fill;
            baseInner.Padding = new Padding(5, 0, 0, 0);

            Label lblB1 = new Label();
            lblB1.Text = "① 第 1 步：新建零件主基体（专属输入框）";
            lblB1.ForeColor = Orange;
            lblB1.Font = new Font("Microsoft YaHei UI", 8.3F, FontStyle.Bold);
            lblB1.Dock = DockStyle.Top;
            lblB1.Height = 17;

            _cboBasePresets = new ComboBox();
            _cboBasePresets.Dock = DockStyle.Top;
            _cboBasePresets.DropDownStyle = ComboBoxStyle.DropDownList;
            _cboBasePresets.Font = new Font("Microsoft YaHei UI", 8.2F, FontStyle.Regular);
            _cboBasePresets.SelectedIndexChanged += OnBasePresetSelected;

            Panel spB = new Panel();
            spB.Dock = DockStyle.Top;
            spB.Height = 3;

            _txtBasePrompt = new TextBox();
            _txtBasePrompt.Dock = DockStyle.Top;
            _txtBasePrompt.Multiline = true;
            _txtBasePrompt.Height = 42;
            _txtBasePrompt.ScrollBars = ScrollBars.Vertical;
            _txtBasePrompt.Font = new Font("Microsoft YaHei UI", 8.6F, FontStyle.Regular);
            _txtBasePrompt.Text = "画一块长100宽60厚10的底板";

            TableLayoutPanel baseBtns = new TableLayoutPanel();
            baseBtns.Dock = DockStyle.Bottom;
            baseBtns.Height = 28;
            baseBtns.ColumnCount = 2;
            baseBtns.RowCount = 1;
            baseBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 58F));
            baseBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 42F));

            _btnBuildLive = MakeBtn("⚡ 新建第1步", Orange, Color.White, 25);
            _btnBuildLive.Dock = DockStyle.Fill;
            _btnBuildLive.Margin = new Padding(0, 1, 2, 1);
            _btnBuildLive.Click += delegate { BuildParametricInSw(); };

            Button btnBaseSteps = MakeBtn("▶ 看制作步骤", Color.White, Graphite, 25);
            btnBaseSteps.Dock = DockStyle.Fill;
            btnBaseSteps.Margin = new Padding(2, 1, 0, 1);
            btnBaseSteps.Click += delegate { RequestRecipeSteps(false); };

            baseBtns.Controls.Add(_btnBuildLive, 0, 0);
            baseBtns.Controls.Add(btnBaseSteps, 1, 0);

            baseInner.Controls.Add(baseBtns);
            baseInner.Controls.Add(_txtBasePrompt);
            baseInner.Controls.Add(spB);
            baseInner.Controls.Add(_cboBasePresets);
            baseInner.Controls.Add(lblB1);

            boxBase.Controls.Add(baseInner);
            boxBase.Controls.Add(baseStripe);

            // ---------------- LIVE ACTIVE PART PROGRESS BAR ----------------
            Panel boxTimeline = new Panel();
            boxTimeline.Dock = DockStyle.Top;
            boxTimeline.Height = 36;
            boxTimeline.BackColor = Graphite;
            boxTimeline.Padding = new Padding(7, 4, 7, 4);

            _lblStepTimeline = new Label();
            _lblStepTimeline.Dock = DockStyle.Fill;
            _lblStepTimeline.ForeColor = Color.FromArgb(167, 243, 208);
            _lblStepTimeline.Font = new Font("Microsoft YaHei UI", 7.9F, FontStyle.Bold);
            _lblStepTimeline.Text = "📍 当前进度：未打开零件 → 先在上方①新建第 1 步";
            _lblStepTimeline.AutoEllipsis = true;
            boxTimeline.Controls.Add(_lblStepTimeline);

            // ---------------- STAGE 2 CARD: DEDICATED NEXT-STEP INPUT ----------------
            Panel boxNext = new Panel();
            boxNext.Dock = DockStyle.Top;
            boxNext.Height = 136;
            boxNext.BackColor = EmeraldSoft;
            boxNext.Padding = new Padding(6, 5, 6, 5);

            Panel nextStripe = new Panel();
            nextStripe.Dock = DockStyle.Left;
            nextStripe.Width = 4;
            nextStripe.BackColor = Emerald;

            Panel nextInner = new Panel();
            nextInner.Dock = DockStyle.Fill;
            nextInner.Padding = new Padding(5, 0, 0, 0);

            _lblNextStageHdr = new Label();
            _lblNextStageHdr.Text = "② 下一步（第 2 步）：在当前零件上继续画（专属框）";
            _lblNextStageHdr.ForeColor = Color.FromArgb(6, 95, 70);
            _lblNextStageHdr.Font = new Font("Microsoft YaHei UI", 8.3F, FontStyle.Bold);
            _lblNextStageHdr.Dock = DockStyle.Top;
            _lblNextStageHdr.Height = 17;

            _cboNextPresets = new ComboBox();
            _cboNextPresets.Dock = DockStyle.Top;
            _cboNextPresets.DropDownStyle = ComboBoxStyle.DropDownList;
            _cboNextPresets.Font = new Font("Microsoft YaHei UI", 8.2F, FontStyle.Regular);
            _cboNextPresets.SelectedIndexChanged += OnNextPresetSelected;

            Panel spN = new Panel();
            spN.Dock = DockStyle.Top;
            spN.Height = 3;

            _txtNextPrompt = new TextBox();
            _txtNextPrompt.Dock = DockStyle.Top;
            _txtNextPrompt.Multiline = true;
            _txtNextPrompt.Height = 46;
            _txtNextPrompt.ScrollBars = ScrollBars.Vertical;
            _txtNextPrompt.BackColor = Color.White;
            _txtNextPrompt.Font = new Font("Microsoft YaHei UI", 8.6F, FontStyle.Regular);
            _txtNextPrompt.Text = "";

            TableLayoutPanel nextBtns = new TableLayoutPanel();
            nextBtns.Dock = DockStyle.Bottom;
            nextBtns.Height = 28;
            nextBtns.ColumnCount = 3;
            nextBtns.RowCount = 1;
            nextBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 44F));
            nextBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 28F));
            nextBtns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 28F));

            _btnAppendNext = MakeBtn("+ 执行第2步", Emerald, Color.White, 25);
            _btnAppendNext.Dock = DockStyle.Fill;
            _btnAppendNext.Margin = new Padding(0, 1, 2, 1);
            _btnAppendNext.Click += delegate { AppendStepInSw(); };

            Button btnNextSteps = MakeBtn("▶ 教程", Color.White, Graphite, 25);
            btnNextSteps.Dock = DockStyle.Fill;
            btnNextSteps.Margin = new Padding(2, 1, 2, 1);
            btnNextSteps.Click += delegate { RequestRecipeSteps(true); };

            Button btnUndo = MakeBtn("↩ 撤销", Color.White, Graphite, 25);
            btnUndo.Dock = DockStyle.Fill;
            btnUndo.Margin = new Padding(2, 1, 0, 1);
            btnUndo.Click += delegate { UndoLastStepInSw(); };

            nextBtns.Controls.Add(_btnAppendNext, 0, 0);
            nextBtns.Controls.Add(btnNextSteps, 1, 0);
            nextBtns.Controls.Add(btnUndo, 2, 0);

            nextInner.Controls.Add(nextBtns);
            nextInner.Controls.Add(_txtNextPrompt);
            nextInner.Controls.Add(spN);
            nextInner.Controls.Add(_cboNextPresets);
            nextInner.Controls.Add(_lblNextStageHdr);

            boxNext.Controls.Add(nextInner);
            boxNext.Controls.Add(nextStripe);

            // ---------------- WRAPPED PINPOINT DIAGNOSTIC & QUICK-FIX CARD ----------------
            _pnlDiagCard = new Panel();
            _pnlDiagCard.Dock = DockStyle.Top;
            _pnlDiagCard.Visible = false;
            _pnlDiagCard.BackColor = CrimsonSoft;
            _pnlDiagCard.BorderStyle = BorderStyle.FixedSingle;
            _pnlDiagCard.Padding = new Padding(6, 5, 6, 5);
            _pnlDiagCard.Height = 112;

            Panel gap1 = new Panel(); gap1.Dock = DockStyle.Top; gap1.Height = 4;
            Panel gap2 = new Panel(); gap2.Dock = DockStyle.Top; gap2.Height = 4;
            Panel gap3 = new Panel(); gap3.Dock = DockStyle.Top; gap3.Height = 4;

            _rtbRecipeSteps = new RichTextBox();
            _rtbRecipeSteps.Dock = DockStyle.Fill;
            _rtbRecipeSteps.ReadOnly = true;
            _rtbRecipeSteps.BackColor = Color.White;
            _rtbRecipeSteps.BorderStyle = BorderStyle.FixedSingle;
            _rtbRecipeSteps.Font = new Font("Microsoft YaHei UI", 8.8F, FontStyle.Regular);

            // WinForms Dock order: Fill first, then Top controls from bottom-most up to top-most
            page.Controls.Add(_rtbRecipeSteps);
            page.Controls.Add(gap3);
            page.Controls.Add(_pnlDiagCard);
            page.Controls.Add(boxNext);
            page.Controls.Add(gap2);
            page.Controls.Add(boxTimeline);
            page.Controls.Add(gap1);
            page.Controls.Add(boxBase);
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

            _pnlAuditToolsCard = new Panel();
            _pnlAuditToolsCard.Dock = DockStyle.Top;
            _pnlAuditToolsCard.Height = 140;
            _pnlAuditToolsCard.BackColor = BgCard;
            _pnlAuditToolsCard.Padding = new Padding(8);

            _btnCleanTree = MakeBtn("★ 一键规范重命名特征树 & 清理废草图", Orange, Color.White, 28);
            _btnCleanTree.Dock = DockStyle.Top;
            _btnCleanTree.Click += delegate { RunOneClickFeatureTreeCleanup(); };

            _spCleanTree = new Panel();
            _spCleanTree.Dock = DockStyle.Top;
            _spCleanTree.Height = 5;

            _quickAsmRamRow = new TableLayoutPanel();
            _quickAsmRamRow.Dock = DockStyle.Top;
            _quickAsmRamRow.Height = 27;
            _quickAsmRamRow.ColumnCount = 2;
            _quickAsmRamRow.RowCount = 1;
            _quickAsmRamRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 54F));
            _quickAsmRamRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 46F));
            _quickAsmRamRow.Margin = new Padding(0);

            _btnAsmDoc = MakeBtn("↗ 装配干涉/配合医生", RoyalBlue, Color.White, 25);
            _btnAsmDoc.Dock = DockStyle.Fill;
            _btnAsmDoc.Margin = new Padding(0, 0, 2, 0);
            _btnAsmDoc.Click += delegate { LocalEngineHost.OpenFullStudioWindow("asmdoctor"); };

            _btnFreeRam = MakeBtn("🧹 释后台内存", Emerald, Color.White, 25);
            _btnFreeRam.Dock = DockStyle.Fill;
            _btnFreeRam.Margin = new Padding(2, 0, 0, 0);
            _btnFreeRam.Click += delegate { RunDeliverableAction("free_ram"); };

            _quickAsmRamRow.Controls.Add(_btnAsmDoc, 0, 0);
            _quickAsmRamRow.Controls.Add(_btnFreeRam, 1, 0);

            _spQuickMat = new Panel();
            _spQuickMat.Dock = DockStyle.Top;
            _spQuickMat.Height = 6;

            _lblMat = new Label();
            _lblMat.Text = "快速赋予常用材料（自动写密度算真实质量）：";
            _lblMat.ForeColor = Muted;
            _lblMat.Font = new Font("Microsoft YaHei UI", 8F, FontStyle.Bold);
            _lblMat.Dock = DockStyle.Top;
            _lblMat.Height = 17;

            _matRow = new Panel();
            _matRow.Dock = DockStyle.Top;
            _matRow.Height = 28;

            Button btnApplyMat = MakeBtn("✓ 赋材质", Graphite, Color.White, 26);
            btnApplyMat.Dock = DockStyle.Right;
            btnApplyMat.Width = 82;
            btnApplyMat.Click += delegate { ApplyQuickMaterial(); };

            _cboMaterials = new ComboBox();
            _cboMaterials.Dock = DockStyle.Fill;
            _cboMaterials.DropDownStyle = ComboBoxStyle.DropDownList;
            _cboMaterials.Font = new Font("Microsoft YaHei UI", 8.6F, FontStyle.Regular);

            _matRow.Controls.Add(_cboMaterials);
            _matRow.Controls.Add(btnApplyMat);

            _pnlAuditToolsCard.Controls.Add(_matRow);
            _pnlAuditToolsCard.Controls.Add(_lblMat);
            _pnlAuditToolsCard.Controls.Add(_spQuickMat);
            _pnlAuditToolsCard.Controls.Add(_quickAsmRamRow);
            _pnlAuditToolsCard.Controls.Add(_spCleanTree);
            _pnlAuditToolsCard.Controls.Add(_btnCleanTree);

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
            page.Controls.Add(_pnlAuditToolsCard);
        }

        private void BuildExportTab(TabPage page)
        {
            page.BackColor = BgCanvas;
            page.Padding = new Padding(10);

            _pnlExportBox = new Panel();
            _pnlExportBox.Dock = DockStyle.Fill;
            _pnlExportBox.BackColor = BgCard;
            _pnlExportBox.Padding = new Padding(12);
            _pnlExportBox.AutoScroll = true;

            _lblExportIntro = new Label();
            _lblExportIntro.Text = "根据您勾选安装的功能模块，在 SolidWorks 内部一键直出对应成果（生成后自动打开文件或目录）：";
            _lblExportIntro.ForeColor = Muted;
            _lblExportIntro.Font = new Font("Microsoft YaHei UI", 8.5F, FontStyle.Regular);
            _lblExportIntro.Dock = DockStyle.Top;
            _lblExportIntro.Height = 38;

            _bViewer3d = MakeBtn("▶ 生成单文件离线 3D 交互展厅 (.HTML)", RoyalBlue, Color.White, 36);
            _bViewer3d.Dock = DockStyle.Top;
            _bViewer3d.Click += delegate { RunDeliverableAction("viewer3d"); };

            _bFlatStl = MakeBtn("▶ 自动摆平最大底面导出 3D 打印 (.STL)", Emerald, Color.White, 34);
            _bFlatStl.Dock = DockStyle.Top;
            _bFlatStl.Click += delegate { RunDeliverableAction("flat_stl"); };

            _bSnap = MakeBtn("▶ 立即拍一份防崩安全快照 (防闪退丢稿)", Graphite, Color.White, 33);
            _bSnap.Dock = DockStyle.Top;
            _bSnap.Click += delegate { RunDeliverableAction("snapshot"); };

            _bPoster = MakeBtn("▶ 生成 1920×1200 工程规格海报 (.PNG)", Orange, Color.White, 35);
            _bPoster.Dock = DockStyle.Top;
            _bPoster.Click += delegate { RunDeliverableAction("poster"); };

            _bViews = MakeBtn("▶ 导出实验报告纯净无杂线四视图 (.PNG)", Graphite, Color.White, 33);
            _bViews.Dock = DockStyle.Top;
            _bViews.Click += delegate { RunDeliverableAction("views"); };

            _bBom = MakeBtn("▶ 导出整机结构化 Excel BOM 表 (.xlsx)", Color.White, Graphite, 33);
            _bBom.Dock = DockStyle.Top;
            _bBom.Click += delegate { RunDeliverableAction("bom"); };

            _bHw = MakeBtn("▶ 打包「交作业防丢件 + 低版本 .x_t 急救包」", Emerald, Color.White, 33);
            _bHw.Dock = DockStyle.Top;
            _bHw.Click += delegate { RunDeliverableAction("homework"); };

            _bRel = MakeBtn("▶ 打包「按工艺分文件夹发厂加工 ZIP」", Orange, Color.White, 35);
            _bRel.Dock = DockStyle.Top;
            _bRel.Click += delegate { RunDeliverableAction("release"); };

            _bFullStudio = MakeBtn("↗ 打开大屏（文件夹批量转换工厂 / 干涉医生）", Color.White, Orange, 33);
            _bFullStudio.Dock = DockStyle.Top;
            _bFullStudio.Click += delegate { LocalEngineHost.OpenFullStudioWindow(IsMod("guard") ? "guard" : "asmdoctor"); };

            _lblExportFeedback = new Label();
            _lblExportFeedback.Dock = DockStyle.Top;
            _lblExportFeedback.Height = 64;
            _lblExportFeedback.ForeColor = Emerald;
            _lblExportFeedback.Font = new Font("Microsoft YaHei UI", 8.5F, FontStyle.Bold);
            _lblExportFeedback.Padding = new Padding(2, 10, 2, 2);

            RefreshExportButtonsForModules();
            page.Controls.Add(_pnlExportBox);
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
                bool wantCoach = true;
                if (st != null && st.ContainsKey("modules") && st["modules"] is Dictionary<string, object>)
                {
                    Dictionary<string, object> mObj = (Dictionary<string, object>)st["modules"];
                    if (mObj.ContainsKey("enabled_modules") && mObj["enabled_modules"] is ArrayList)
                    {
                        ArrayList em = (ArrayList)mObj["enabled_modules"];
                        wantCoach = em.Contains("recipe") || em.Contains("finder");
                    }
                }
                Dictionary<string, object> coach = wantCoach
                    ? LocalEngineHost.RequestJson("GET", "/api/coach_init", null, 8000)
                    : null;

                if (!this.IsDisposed)
                {
                    this.BeginInvoke(new Action(delegate
                    {
                        if (st != null && st.ContainsKey("modules") && st["modules"] is Dictionary<string, object>)
                        {
                            ApplyModulesFromPayload((Dictionary<string, object>)st["modules"]);
                        }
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
                _coachCatalogLoaded = true;
                _suppressPresetEvents = true;
                _templatesList = new ArrayList();

                Dictionary<string, object> s1 = new Dictionary<string, object>();
                s1["label"] = "简单底板 (100×60×10)";
                s1["prompt"] = "画一块长100宽60厚10的底板";
                _templatesList.Add(s1);

                Dictionary<string, object> s2 = new Dictionary<string, object>();
                s2["label"] = "实心圆柱 (Ø40×高60)";
                s2["prompt"] = "画一个直径40高60的圆柱";
                _templatesList.Add(s2);

                if (coach.ContainsKey("templates") && coach["templates"] is ArrayList)
                {
                    foreach (object tObj in (ArrayList)coach["templates"])
                    {
                        Dictionary<string, object> t = tObj as Dictionary<string, object>;
                        if (t != null)
                        {
                            _templatesList.Add(t);
                        }
                    }
                }

                _cboBasePresets.Items.Clear();
                foreach (object tObj in _templatesList)
                {
                    Dictionary<string, object> t = tObj as Dictionary<string, object>;
                    if (t != null)
                    {
                        _cboBasePresets.Items.Add("模板：" + GetStr(t, "label", ""));
                    }
                }
                if (_cboBasePresets.Items.Count > 0)
                {
                    _cboBasePresets.SelectedIndex = 0;
                    _txtBasePrompt.Text = GetStr(_templatesList[0] as Dictionary<string, object>, "prompt", "");
                }

                _cboNextPresets.Items.Clear();
                _cboNextPresets.Items.Add("快捷填空：点此选下一步动作（或直接在下框输入）...");
                _incTemplatesList = new ArrayList();
                if (coach.ContainsKey("incremental_templates") && coach["incremental_templates"] is ArrayList)
                {
                    _incTemplatesList = (ArrayList)coach["incremental_templates"];
                    foreach (object tObj in _incTemplatesList)
                    {
                        Dictionary<string, object> t = tObj as Dictionary<string, object>;
                        if (t != null)
                        {
                            _cboNextPresets.Items.Add("+ " + GetStr(t, "label", "").Replace("第2步示例：", ""));
                        }
                    }
                }
                _cboNextPresets.SelectedIndex = 0;
                _suppressPresetEvents = false;

                RequestRecipeSteps(false);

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

        private void OnBasePresetSelected(object sender, EventArgs e)
        {
            if (_suppressPresetEvents) return;
            int idx = _cboBasePresets.SelectedIndex;
            if (idx >= 0 && idx < _templatesList.Count)
            {
                Dictionary<string, object> t = _templatesList[idx] as Dictionary<string, object>;
                if (t != null)
                {
                    _txtBasePrompt.Text = GetStr(t, "prompt", "");
                    ClearDiagCard();
                    RequestRecipeSteps(false);
                }
            }
        }

        private void OnNextPresetSelected(object sender, EventArgs e)
        {
            if (_suppressPresetEvents) return;
            int idx = _cboNextPresets.SelectedIndex - 1;
            if (idx >= 0 && idx < _incTemplatesList.Count)
            {
                Dictionary<string, object> t = _incTemplatesList[idx] as Dictionary<string, object>;
                if (t != null)
                {
                    _txtNextPrompt.Text = GetStr(t, "prompt", "");
                    ClearDiagCard();
                    RequestRecipeSteps(true);
                    _txtNextPrompt.Focus();
                }
            }
        }

        private void AppendRtfLine(Color col, float ptSize, FontStyle style, string text)
        {
            _rtbRecipeSteps.SelectionStart = _rtbRecipeSteps.TextLength;
            _rtbRecipeSteps.SelectionLength = 0;
            _rtbRecipeSteps.SelectionColor = col;
            _rtbRecipeSteps.SelectionFont = new Font("Microsoft YaHei UI", ptSize, style);
            _rtbRecipeSteps.AppendText(text + Environment.NewLine);
            _rtbRecipeSteps.SelectionColor = _rtbRecipeSteps.ForeColor;
        }

        private void ClearDiagCard()
        {
            if (this.IsDisposed) return;
            if (this.InvokeRequired)
            {
                this.BeginInvoke(new Action(ClearDiagCard));
                return;
            }
            _pnlDiagCard.Visible = false;
            _pnlDiagCard.Controls.Clear();
        }

        private void RenderDiagCardUI(Dictionary<string, object> diag, string fallbackErr, string stage)
        {
            if (this.IsDisposed) return;
            if (this.InvokeRequired)
            {
                this.BeginInvoke(new Action(delegate { RenderDiagCardUI(diag, fallbackErr, stage); }));
                return;
            }
            _pnlDiagCard.SuspendLayout();
            _pnlDiagCard.Controls.Clear();

            string errTitle = diag != null ? GetStr(diag, "error_title", fallbackErr) : fallbackErr;
            string recSum = diag != null ? GetStr(diag, "recognized_summary", "") : "";
            string errDet = diag != null ? GetStr(diag, "error_detail", fallbackErr) : fallbackErr;
            string howFix = diag != null ? GetStr(diag, "how_to_fix", "") : "";
            string redir = diag != null ? GetStr(diag, "redirect_stage", "") : "";
            ArrayList missing = (diag != null && diag.ContainsKey("missing_fields") && diag["missing_fields"] is ArrayList)
                ? (ArrayList)diag["missing_fields"] : new ArrayList();

            // 1. Always write the full untruncated diagnosis clearly at the top of the scrollable steps viewer too!
            _rtbRecipeSteps.Clear();
            AppendRtfLine(Crimson, 9.5F, FontStyle.Bold, "⚠️ 这一步未能执行 —— 原因与补救方法：");
            AppendRtfLine(Crimson, 9.0F, FontStyle.Bold, "【错在哪】" + errTitle);
            if (recSum.Length > 0)
            {
                AppendRtfLine(Emerald, 8.6F, FontStyle.Bold, "【已听懂】" + recSum);
            }
            if (errDet.Length > 0 && errDet != errTitle)
            {
                AppendRtfLine(Graphite, 8.6F, FontStyle.Regular, "【详情】" + errDet);
            }
            if (howFix.Length > 0)
            {
                AppendRtfLine(Orange, 8.6F, FontStyle.Bold, "【怎么改】" + howFix);
            }

            // 2. Compact interactive inline fixer right under the input boxes!
            Label lblErrHdr = new Label();
            lblErrHdr.Dock = DockStyle.Top;
            lblErrHdr.Height = 36;
            lblErrHdr.ForeColor = Crimson;
            lblErrHdr.Font = new Font("Microsoft YaHei UI", 8.2F, FontStyle.Bold);
            lblErrHdr.Text = "⚠️ " + errTitle;

            if (missing.Count > 0)
            {
                List<TextBox> valBoxes = new List<TextBox>();
                List<string> patchTpls = new List<string>();

                FlowLayoutPanel fillFlow = new FlowLayoutPanel();
                fillFlow.Dock = DockStyle.Top;
                fillFlow.Height = missing.Count > 1 ? 58 : 32;
                fillFlow.WrapContents = true;
                fillFlow.Margin = new Padding(0);

                for (int i = 0; i < missing.Count; i++)
                {
                    Dictionary<string, object> m = missing[i] as Dictionary<string, object>;
                    if (m == null) continue;
                    Label lm = new Label();
                    lm.AutoSize = true;
                    lm.Text = GetStr(m, "label", "尺寸") + ":";
                    lm.ForeColor = Graphite;
                    lm.Font = new Font("Microsoft YaHei UI", 8.0F, FontStyle.Bold);
                    lm.Margin = new Padding(0, 5, 2, 2);

                    TextBox tb = new TextBox();
                    tb.Width = 54;
                    tb.Font = new Font("Consolas", 8.6F, FontStyle.Bold);
                    tb.Text = GetStr(m, "default", "10");
                    tb.Margin = new Padding(0, 2, 6, 2);

                    valBoxes.Add(tb);
                    patchTpls.Add(GetStr(m, "patch_template", "，{val}"));
                    fillFlow.Controls.Add(lm);
                    fillFlow.Controls.Add(tb);
                }

                Button btnPatchRun = MakeBtn(stage == "base" ? "⚡ 补齐尺寸并新建第1步" : "⚡ 补齐尺寸并立即执行此步", stage == "base" ? Orange : Emerald, Color.White, 25);
                btnPatchRun.Dock = DockStyle.Bottom;
                btnPatchRun.Click += delegate
                {
                    TextBox targetBox = (stage == "base") ? _txtBasePrompt : _txtNextPrompt;
                    string cur = (targetBox.Text ?? "").Trim().TrimEnd('。', '；', ';', '，', ',');
                    for (int k = 0; k < valBoxes.Count; k++)
                    {
                        string v = (valBoxes[k].Text ?? "").Trim();
                        string tpl = patchTpls[k];
                        if (tpl.Contains("{val}"))
                        {
                            if (v.Length == 0) { SetStatus("请填入缺失的毫米数值", true); return; }
                            cur += tpl.Replace("{val}", v);
                        }
                        else if (v.Length > 0)
                        {
                            cur += "，" + v;
                        }
                        else
                        {
                            cur += tpl;
                        }
                    }
                    targetBox.Text = cur;
                    ClearDiagCard();
                    if (stage == "base") BuildParametricInSw();
                    else AppendStepInSw();
                };

                _pnlDiagCard.Height = missing.Count > 1 ? 132 : 106;
                _pnlDiagCard.Controls.Add(btnPatchRun);
                _pnlDiagCard.Controls.Add(fillFlow);
                _pnlDiagCard.Controls.Add(lblErrHdr);
            }
            else if (redir == "incremental" || redir == "base")
            {
                Button btnRedir = MakeBtn(
                    redir == "incremental" ? "👉 一键移到下方【下一步框】并画到当前零件" : "👉 一键移到上方【第1步框】新建此零件",
                    redir == "incremental" ? Emerald : Orange,
                    Color.White,
                    25
                );
                btnRedir.Dock = DockStyle.Bottom;
                btnRedir.Click += delegate
                {
                    if (redir == "incremental")
                    {
                        _txtNextPrompt.Text = _txtBasePrompt.Text;
                        ClearDiagCard();
                        AppendStepInSw();
                    }
                    else
                    {
                        _txtBasePrompt.Text = _txtNextPrompt.Text;
                        ClearDiagCard();
                        BuildParametricInSw();
                    }
                };
                _pnlDiagCard.Height = 82;
                _pnlDiagCard.Controls.Add(btnRedir);
                _pnlDiagCard.Controls.Add(lblErrHdr);
            }
            else
            {
                Label lblSub = new Label();
                lblSub.Dock = DockStyle.Fill;
                lblSub.ForeColor = Graphite;
                lblSub.Font = new Font("Microsoft YaHei UI", 8.0F, FontStyle.Regular);
                lblSub.Text = errDet;
                _pnlDiagCard.Height = 96;
                _pnlDiagCard.Controls.Add(lblSub);
                _pnlDiagCard.Controls.Add(lblErrHdr);
            }

            _pnlDiagCard.ResumeLayout();
            _pnlDiagCard.Visible = true;
        }

        private void RequestRecipeSteps(bool isIncremental)
        {
            string desc = ((isIncremental ? _txtNextPrompt.Text : _txtBasePrompt.Text) ?? "").Trim();
            string stage = isIncremental ? "incremental" : "base";
            if (desc.Length == 0)
            {
                RenderDiagCardUI(null, isIncremental ? "请先在【② 下一步专属输入框】填写要叠加的特征（或从上方快捷填空下拉框点选）" : "请先在【① 第 1 步输入框】填写要新建的主基体形状与毫米尺寸", stage);
                return;
            }
            SetStatus(isIncremental ? "正在拆解下一步手动操作步骤..." : "正在拆解第 1 步建模操作卡片...", false);
            Task.Run(delegate
            {
                Dictionary<string, object> body = new Dictionary<string, object>();
                body["description"] = desc;
                body["incremental"] = isIncremental;
                Dictionary<string, object> res = LocalEngineHost.RequestJson("POST", "/api/recipe", body, 10000);
                if (!this.IsDisposed)
                {
                    this.BeginInvoke(new Action(delegate
                    {
                        if (GetBool(res, "ok") && res.ContainsKey("recipe") && res["recipe"] is Dictionary<string, object>)
                        {
                            Dictionary<string, object> rec = (Dictionary<string, object>)res["recipe"];
                            Dictionary<string, object> diag = rec.ContainsKey("diagnosis") ? (rec["diagnosis"] as Dictionary<string, object>) : null;
                            if (diag != null && !GetBool(diag, "ok"))
                            {
                                RenderDiagCardUI(diag, GetStr(diag, "error_title", "尺寸信息不足"), stage);
                                SetStatus(GetStr(diag, "error_title", "请补充缺失尺寸"), true);
                            }
                            else
                            {
                                ClearDiagCard();
                                RenderRecipeToBox(rec);
                                SetStatus(isIncremental ? "本步教程已生成（点绿色『+ 执行』直接画到零件上）" : "制作步骤已就绪（点橙色『⚡ 新建第1步』创建零件）", false);
                            }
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

            _rtbRecipeSteps.Clear();
            string prepTip = GetStr(rec, "prep_tip", "");
            if (prepTip.Length > 0)
            {
                AppendRtfLine(Muted, 8.1F, FontStyle.Bold, "🛡️ " + prepTip);
            }

            if (rec.ContainsKey("order_tips") && rec["order_tips"] is ArrayList)
            {
                ArrayList tips = (ArrayList)rec["order_tips"];
                foreach (object w in tips)
                {
                    AppendRtfLine(Amber, 8.2F, FontStyle.Bold, "• " + Convert.ToString(w));
                }
            }
            AppendRtfLine(Color.FromArgb(203, 213, 225), 8.0F, FontStyle.Regular, new string('─', 28));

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
                    string opType = GetStr(s, "op_type", "add");
                    Color tagCol = Orange;
                    if (opType == "base") tagCol = RoyalBlue;
                    else if (opType == "cut") tagCol = Crimson;
                    else if (opType == "modify") tagCol = Emerald;

                    int stepNo = GetInt(s, "step", 1);
                    string badge = GetStr(s, "op_badge", GetStr(s, "phase", "工序"));
                    AppendRtfLine(tagCol, 9.0F, FontStyle.Bold, string.Format("━━ 第 {0} 步 【{1}】 ━━", stepNo, badge));
                    AppendRtfLine(Graphite, 8.9F, FontStyle.Bold, GetStr(s, "title", ""));
                    AppendRtfLine(Color.FromArgb(51, 65, 85), 8.4F, FontStyle.Bold, "  ① 在哪画：" + GetStr(s, "target_where", "目标基准面/表面"));
                    AppendRtfLine(tagCol, 8.4F, FontStyle.Bold, "  ② 点菜单：" + GetStr(s, "menu", "") + "  [" + GetStr(s, "shortcut", "") + "]");
                    AppendRtfLine(Graphite, 8.5F, FontStyle.Regular, "  ③ 怎么做：" + GetStr(s, "detail", "").Replace("\n", "\n     "));
                    AppendRtfLine(Muted, 6.5F, FontStyle.Regular, "");
                }
            }

            string finTip = GetStr(rec, "finish_tip", "");
            if (finTip.Length > 0)
            {
                AppendRtfLine(Emerald, 8.1F, FontStyle.Bold, "✓ " + finTip);
            }
            _rtbRecipeSteps.SelectionStart = 0;
            _rtbRecipeSteps.ScrollToCaret();
        }

        private void BuildParametricInSw()
        {
            string desc = (_txtBasePrompt.Text ?? "").Trim();
            if (desc.Length == 0)
            {
                RenderDiagCardUI(null, "第 1 步输入框为空：请先写明要新建的主基体形状与毫米尺寸", "base");
                SetStatus("请先在①第1步框输入主基体形状与尺寸", true);
                return;
            }
            SetStatus("正在校验尺寸并在 SolidWorks 中新建第 1 步模型...", false);
            Task.Run(delegate
            {
                Dictionary<string, object> body = new Dictionary<string, object>();
                body["description"] = desc;
                body["target"] = "live";
                Dictionary<string, object> res = LocalEngineHost.RequestJson("POST", "/api/build_recipe_part", body, 45000);
                if (GetBool(res, "ok"))
                {
                    if (!this.IsDisposed)
                    {
                        this.BeginInvoke(new Action(delegate
                        {
                            ClearDiagCard();
                            if (res.ContainsKey("recipe") && res["recipe"] is Dictionary<string, object>)
                            {
                                RenderRecipeToBox((Dictionary<string, object>)res["recipe"]);
                            }
                            _txtNextPrompt.Focus();
                        }));
                    }
                    SetStatus(GetStr(res, "message", "第 1 步新建完成！请在②下一步框继续叠加特征"), false);
                    TriggerRefreshReport(false);
                }
                else
                {
                    Dictionary<string, object> diag = res.ContainsKey("diagnosis") ? (res["diagnosis"] as Dictionary<string, object>) : null;
                    RenderDiagCardUI(diag, GetStr(res, "error", "新建零件失败"), "base");
                    SetStatus(diag != null ? GetStr(diag, "error_title", "请补充缺失尺寸") : GetStr(res, "error", "自动建模失败"), true);
                }
            });
        }

        private void AppendStepInSw()
        {
            string desc = (_txtNextPrompt.Text ?? "").Trim();
            if (desc.Length == 0)
            {
                RenderDiagCardUI(null, "下一步输入框为空：请先在【② 下一步专属框】写下要打的孔、槽、凸台或圆角及毫米尺寸", "incremental");
                SetStatus("请先在②下一步专属框输入特征与尺寸", true);
                return;
            }
            SetStatus("正在校验尺寸并在当前零件上继续叠加这一步...", false);
            Task.Run(delegate
            {
                Dictionary<string, object> body = new Dictionary<string, object>();
                body["description"] = desc;
                body["target"] = "live";
                Dictionary<string, object> res = LocalEngineHost.RequestJson("POST", "/api/append_feature", body, 45000);
                if (GetBool(res, "ok"))
                {
                    if (!this.IsDisposed)
                    {
                        this.BeginInvoke(new Action(delegate
                        {
                            ClearDiagCard();
                            _txtNextPrompt.Text = "";
                            _suppressPresetEvents = true;
                            if (_cboNextPresets.Items.Count > 0) _cboNextPresets.SelectedIndex = 0;
                            _suppressPresetEvents = false;
                            if (res.ContainsKey("recipe") && res["recipe"] is Dictionary<string, object>)
                            {
                                RenderRecipeToBox((Dictionary<string, object>)res["recipe"]);
                            }
                            _txtNextPrompt.Focus();
                        }));
                    }
                    SetStatus(GetStr(res, "message", "已在当前模型上叠加特征！"), false);
                    TriggerRefreshReport(false);
                }
                else
                {
                    Dictionary<string, object> diag = res.ContainsKey("diagnosis") ? (res["diagnosis"] as Dictionary<string, object>) : null;
                    RenderDiagCardUI(diag, GetStr(res, "error", "叠加特征失败"), "incremental");
                    SetStatus(diag != null ? GetStr(diag, "error_title", "这一步未能执行") : GetStr(res, "error", "叠加特征失败"), true);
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
                    bool needTree = IsMod("tree") || IsMod("recipe");
                    if (res != null && res.ContainsKey("modules") && res["modules"] is Dictionary<string, object>)
                    {
                        Dictionary<string, object> mObj = (Dictionary<string, object>)res["modules"];
                        if (mObj.ContainsKey("enabled_modules") && mObj["enabled_modules"] is ArrayList)
                        {
                            ArrayList em = (ArrayList)mObj["enabled_modules"];
                            needTree = em.Contains("tree") || em.Contains("recipe");
                        }
                    }
                    Dictionary<string, object> treeRes = null;
                    if (needTree && GetBool(res, "ok") && res.ContainsKey("report") && res["report"] is Dictionary<string, object>)
                    {
                        Dictionary<string, object> rep = (Dictionary<string, object>)res["report"];
                        ArrayList comps = (rep.ContainsKey("components") && rep["components"] is ArrayList) ? (ArrayList)rep["components"] : new ArrayList();
                        if (comps.Count > 0)
                        {
                            Dictionary<string, object> c0 = comps[0] as Dictionary<string, object>;
                            if (c0 != null)
                            {
                                string pid = GetStr(c0, "id", "");
                                string fp = GetStr(c0, "file_path", "");
                                string q = string.Format("/api/feature_tree?part_id={0}&file_path={1}", Uri.EscapeDataString(pid), Uri.EscapeDataString(fp));
                                treeRes = LocalEngineHost.RequestJson("GET", q, null, 15000);
                            }
                        }
                    }
                    if (!this.IsDisposed)
                    {
                        this.BeginInvoke(new Action(delegate
                        {
                            RenderReportUI(res, treeRes);
                        }));
                    }
                }
                finally
                {
                    _busyRefreshing = false;
                }
            });
        }

        private void RenderReportUI(Dictionary<string, object> res, Dictionary<string, object> treeRes)
        {
            if (!GetBool(res, "ok") || !res.ContainsKey("report"))
            {
                SetStatus(GetStr(res, "error", "读取模型失败"), true);
                return;
            }
            if (res.ContainsKey("modules") && res["modules"] is Dictionary<string, object>)
            {
                ApplyModulesFromPayload((Dictionary<string, object>)res["modules"]);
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
            if (IsMod("audit"))
            {
                _lblScoreBadge.Text = string.Format("健康 {0}/100", score);
                _lblScoreBadge.ForeColor = score >= 88 ? Color.FromArgb(52, 211, 153) : (score >= 68 ? Color.FromArgb(251, 191, 36) : Color.FromArgb(248, 113, 113));
            }
            else
            {
                _lblScoreBadge.Text = string.Format("已装 {0}/10", _enabledMods.Count);
                _lblScoreBadge.ForeColor = Color.FromArgb(253, 186, 116);
            }

            if (res.ContainsKey("ram") && res["ram"] is Dictionary<string, object>)
            {
                Dictionary<string, object> ram = (Dictionary<string, object>)res["ram"];
                string lvl = GetStr(ram, "level", "ok");
                string swMb = GetStr(ram, "sw_priv_mb", "0");
                string sysPct = GetStr(ram, "sys_used_pct", "0");
                _lblStatusLine.Text = string.Format("● 离线直连 | SW 内存 {0}MB · 整机 {1}%", swMb, sysPct);
                _lblStatusLine.ForeColor = lvl == "critical" ? Crimson : (lvl == "warn" ? Amber : Emerald);
            }

            _componentsList = (rep.ContainsKey("components") && rep["components"] is ArrayList) ? (ArrayList)rep["components"] : new ArrayList();

            // Update Live Step Timeline & Next-Step Number!
            if (_componentsList.Count == 0)
            {
                _lblStepTimeline.Text = "📍 当前进度：未打开零件 → 请先在上方①新建第 1 步基体";
                _lblNextStageHdr.Text = "② 下一步（第 2 步）：在当前零件上继续画（专属框）";
                _btnAppendNext.Text = "+ 执行第2步";
            }
            else
            {
                List<string> solidNames = new List<string>();
                if (treeRes != null && GetBool(treeRes, "ok") && treeRes.ContainsKey("tree") && treeRes["tree"] is Dictionary<string, object>)
                {
                    Dictionary<string, object> tr = (Dictionary<string, object>)treeRes["tree"];
                    ArrayList fList = (tr.ContainsKey("features") && tr["features"] is ArrayList) ? (ArrayList)tr["features"] : new ArrayList();
                    foreach (object fo in fList)
                    {
                        Dictionary<string, object> fd = fo as Dictionary<string, object>;
                        if (fd != null && !GetBool(fd, "is_orphan_sketch"))
                        {
                            solidNames.Add(GetStr(fd, "name", ""));
                        }
                    }
                }
                int doneCnt = solidNames.Count;
                int nextNo = doneCnt + 1;
                string tailPreview = doneCnt == 0 ? "空零件" : (doneCnt <= 2 ? string.Join(" → ", solidNames.ToArray()) : ("…" + solidNames[doneCnt - 2] + " → " + solidNames[doneCnt - 1]));
                _lblStepTimeline.Text = string.Format("📍 已完成 {0} 步 ({1}) → 待画第 {2} 步", doneCnt, tailPreview, nextNo);
                _lblNextStageHdr.Text = string.Format("② 下一步（第 {0} 步）：在当前零件上继续画（专属框）", nextNo);
                _btnAppendNext.Text = string.Format("+ 执行第{0}步", nextNo);
            }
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
                    if (kind == "free_ram")
                    {
                        Dictionary<string, object> fr = LocalEngineHost.RequestJson("POST", "/api/release_inactive_docs", new Dictionary<string, object>(), 20000);
                        SetStatus(GetStr(fr, "message", "已释放后台文档"), !GetBool(fr, "ok"));
                        return;
                    }
                    if (kind == "snapshot")
                    {
                        Dictionary<string, object> sr = LocalEngineHost.RequestJson("POST", "/api/snapshot_create", new Dictionary<string, object>(), 30000);
                        SetStatus(GetStr(sr, "message", "快照完成"), !GetBool(sr, "ok"));
                        if (GetBool(sr, "ok") && !this.IsDisposed)
                        {
                            this.BeginInvoke(new Action(delegate { _lblExportFeedback.Text = "✅ " + GetStr(sr, "message", "已保存防崩快照"); }));
                        }
                        return;
                    }
                    string apiPath = "/api/export_spec_poster";
                    if (kind == "views") apiPath = "/api/export_four_views";
                    else if (kind == "homework") apiPath = "/api/export_homework_zip";
                    else if (kind == "release") apiPath = "/api/export_release_zip";
                    else if (kind == "viewer3d") apiPath = "/api/export_3d_viewer";
                    else if (kind == "flat_stl") apiPath = "/api/export_auto_flat_stl";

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
                    else if (kind == "viewer3d" && fileName.Length > 0)
                    {
                        targetPath = Path.Combine(exportsDir, "showroom3d", fileName);
                    }
                    else if (kind == "flat_stl" && fileName.Length > 0)
                    {
                        targetPath = Path.Combine(exportsDir, "auto_flat_stl", fileName);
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
                    if (fileOrDir.EndsWith(".png", StringComparison.OrdinalIgnoreCase) || fileOrDir.EndsWith(".html", StringComparison.OrdinalIgnoreCase))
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
    [Guid("FC94E7B2-5C41-4A9E-B832-7F16C2026077")]
    [ProgId("Rockbell.SwTaskpaneAddin7")]
    [ClassInterface(ClassInterfaceType.None)]
    public class RockbellSwAddin : ISwAddin
    {
        public const string AddinGuid = "{FC94E7B2-5C41-4A9E-B832-7F16C2026077}";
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
                        hosted = ComUtil.Inv(_taskpaneView, "AddControl", "Rockbell.TaskpaneUI7", "");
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
