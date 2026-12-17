using System;
using System.Collections.Generic;
using Godot;
using AtlasWorld.Client.Content;
using AtlasWorld.Client.Meta;
using AtlasWorld.Client.World;

namespace AtlasWorld.Client.UI.Widgets
{
    /// <summary>
    /// Split-screen Wardrobe, Equipment Refine (+0..+15) &amp; Monster Card Socket Modal aligned to the Joymify Design System.
    /// Features:
    /// - Left: Interactive 3D Character SubViewport with touch swipe-to-rotate
    /// - Right: Category tabs (Weapons, Armor, Hair, Sets) + Item Card Grid with Joymify rarity borders
    /// - Bottom Tray: Stat bonuses, [ทดลอง Try On], [สวมใส่ Equip], [ตีบวก Refine +1], and [ใส่การ์ด Socket Card]
    /// - 100% NativeAOT safe, zero raw hex values, fully driven by Design tokens
    /// </summary>
    public partial class WardrobeModal : Control
    {
        [Signal]
        public delegate void ItemEquippedEventHandler(string slot, string itemId);

        [Signal]
        public delegate void ModalClosedEventHandler();

        [Export] public Node3D PreviewAvatar = null!;
        [Export] public Control ViewportTouchArea = null!;
        [Export] public Button CloseButton = null!;
        [Export] public Button ResetRotationBtn = null!;
        [Export] public GridContainer ItemGrid = null!;
        [Export] public Label SelectedItemTitle = null!;
        [Export] public Label SelectedItemStats = null!;
        [Export] public Button TryOnBtn = null!;
        [Export] public Button EquipBtn = null!;

        // Tab buttons
        [Export] public Button TabWeapons = null!;
        [Export] public Button TabArmor = null!;
        [Export] public Button TabHair = null!;
        [Export] public Button TabSets = null!;

        private AnimationController? _previewAnim;
        private string _activeCategory = "weapons";
        private string? _selectedItemId = null;
        private readonly Dictionary<string, string> _equippedSlots = new();
        private MmorpgGrowthManager? _growth;
        private Button? _refineBtn;
        private Button? _socketCardBtn;
        private Label? _growthSummaryLabel;

        // F-402 W1B: face customization controls created programmatically
        private Button? _tabAccessories;
        private OptionButton? _eyeColorPicker;
        private CheckButton? _heterochromiaToggle;
        private OptionButton? _eyeColorRightPicker;
        private OptionButton? _eyebrowPicker;

        // F-402 W1B: cached face customization state for re-apply across outfit swaps
        private Color _cachedEyeColorLeft = new(0.25f, 0.60f, 0.85f, 1.0f);
        private Color? _cachedEyeColorRight;
        private string? _cachedEyebrowPath = "res://assets/characters/face/eyebrow_01_soft_arch.png";
        private Color _cachedEyebrowTint = new(0.25f, 0.20f, 0.18f, 1.0f);

        public event Action<string>? GrowthActionTriggered;
        public event Action<Color, Color?>? EyeColorChanged;
        public event Action<Texture2D?, Color?>? EyebrowOverlayChanged;

        public record WardrobeItem(string Id, string Name, string Slot, int Rarity, string Stats, Color ColorTint, string? AssetPath = null,
            string? AttachBone = null, string[]? HideBodyRegions = null, string? ManifestId = null);

        /// <summary>Pull-only female-elf pilot base (W2A); tracked scenes never reference studio-cache (Guard W).</summary>
        public const string PilotBaseScenePath = "res://studio-cache/char_elf_f_base.glb";
        public const string PilotBaseManifestId = "char_elf_f_base";
        public const string FallbackBaseScenePath = "res://studio-cache/ea2829d7c7e95a31010276acea48363a6bb8c997a8bfc1f307f29db0e03b85f9.glb";
        public const string PreviewModelName = "PreviewModel";

        /// <summary>Wardrobe weapon item id → <see cref="WeaponSocket"/> catalog key (hand socket + calibrated scale).</summary>
        public static readonly Dictionary<string, string> WeaponKeys = new()
        {
            ["wpn_sword_01"] = "kk_sword_a",
            ["wpn_sword_02"] = "claymore",
            ["wpn_staff_01"] = "kk_staff_a",
            ["wpn_staff_02"] = "kk_staff_b",
            ["wpn_bow_01"]   = "kk_bow_a",
            ["wpn_spear_01"] = "kk_halberd",
        };

        private static readonly Dictionary<string, List<WardrobeItem>> CatalogItems = new()
        {
            ["weapons"] = new()
            {
                new("wpn_sword_01", "Bronze Sword [ดาบทองแดง]", "weapon", 1, "P.ATK +24 | HIT +5", Design.Palette.Sand400, "res://assets/weapons/kk_sword_a.glb"),
                new("wpn_sword_02", "Knight's Claymore [ดาบอัศวิน]", "weapon", 2, "P.ATK +65 | STR +4", Design.Palette.Success, "res://assets/weapons/claymore.glb"),
                new("wpn_staff_01", "Oak Rod [คฑาโอ๊ค]", "weapon", 1, "M.ATK +32 | INT +3", Design.Palette.Sand400, "res://assets/weapons/kk_staff_a.glb"),
                new("wpn_staff_02", "Holy Wing Wand [คฑาปีกศักดิ์สิทธิ์]", "weapon", 3, "M.ATK +145 | INT +12 | CAST -10%", Design.Palette.Info, "res://assets/weapons/kk_staff_b.glb"),
                new("wpn_bow_01", "Hunter Bow [ธนูพราน]", "weapon", 2, "P.ATK +52 | DEX +6", Design.Palette.Success, "res://assets/weapons/kk_bow_a.glb"),
                new("wpn_spear_01", "Dragon Halberd [หอกมังกร]", "weapon", 4, "P.ATK +190 | CRIT +15 | FIRE DMG +20%", Design.Palette.Bronze400, "res://assets/weapons/kk_halberd.glb"),
            },
            ["armor"] = new()
            {
                new("arm_tunic_01", "Novice Tunic [เสื้อผู้เริ่มต้น]", "armor", 1, "P.DEF +12 | HP +150", Design.Palette.Sand400),
                new("arm_plate_01", "Silver Iron Plate [เกราะเหล็กเงิน]", "armor", 2, "P.DEF +58 | VIT +5 | HP +800", Design.Palette.Success),
                new("arm_robe_01", "Mage's Silk Robe [เสื้อคลุมผ้าไหม]", "armor", 3, "M.DEF +75 | MAX SP +350 | INT +8", Design.Palette.Info),
                new("arm_sailor_01", "Sailor Uniform [ชุดกลาสี]", "armor", 4, "ALL STATS +5 | MOVEMENT +15%", Design.Palette.Bronze400),
                new("arm_elf_hearthbloom_scout", "Hearthbloom Explorer [ชุดนักสำรวจฮาร์ธบลูม]", "armor", 3, "P.DEF +40 | AGI +6 | MOVEMENT +5%", Design.Palette.Success,
                    "res://studio-cache/elf_f_hearthbloom_scout.glb", HideBodyRegions: new[] { "head", "torso", "arms", "legs", "hands", "feet" },
                    ManifestId: "outfit:elf_f_hearthbloom_scout"),
                new("arm_elf_silvercrest_vanguard", "Silvercrest Vanguard [เกราะหน้ากองซิลเวอร์เครสต์]", "armor", 4, "P.DEF +85 | VIT +6 | HP +900", Design.Palette.Info,
                    "res://studio-cache/elf_f_silvercrest_vanguard.glb", HideBodyRegions: new[] { "head", "torso", "arms", "legs", "hands", "feet" },
                    ManifestId: "outfit:elf_f_silvercrest_vanguard"),
                new("arm_elf_glaze_singer", "Lunar Glaze Singer Robe [ชุดคลุมนักร้องเคลือบจันทรา]", "armor", 4, "M.DEF +80 | INT +7 | MAX SP +400", Design.Palette.Info,
                    "res://studio-cache/elf_f_glaze_singer.glb", HideBodyRegions: new[] { "head", "torso", "arms", "legs", "hands", "feet" },
                    ManifestId: "outfit:elf_f_glaze_singer"),
            },
            ["hair"] = new()
            {
                new("hair_adventurer", "Adventurer Cut [ผมสั้นนักผจญภัย]", "hair", 1, "FASHION +10", Design.Palette.Sand200),
                new("hair_twintail", "Sailor Twintail [ทวินเทลสีส้ม]", "hair", 3, "FASHION +50 | CHARM +8", Design.Palette.Gold400),
                new("hair_ponytail", "Knight's Ponytail [หางม้าอัศวิน]", "hair", 2, "FASHION +30 | AGI +2", Design.Palette.Bronze400),
                new("hair_elf_long_wave", "Elf Long Wave [ผมยาวลอนเอลฟ์]", "hair", 3, "FASHION +45 | CHARM +6", Design.Palette.Gold400,
                    "res://studio-cache/hair_elf_long_wave.glb", AttachBone: "Head", ManifestId: "hair:elf_long_wave"),
                new("hair_elf_glaze_bob", "Glaze Singer Bob [ผมบ็อบนักร้องเคลือบ]", "hair", 2, "FASHION +30 | CHARM +4", Design.Palette.Sand200,
                    "res://studio-cache/hair_elf_glaze_bob.glb", AttachBone: "Head", ManifestId: "hair:elf_glaze_bob"),
            },
            ["sets"] = new()
            {
                new("set_sailor_bunny", "Sailor Bunny Set [กระต่ายน้อยกลาสี]", "set", 4, "SET: HP +1,500 | ALL DMG +12% | ATK SPD +10%", Design.Palette.Gold500),
                new("set_phantom_dance", "Phantom Dance Set [ระบำมายา]", "set", 4, "SET: CRIT +20 | CRIT DMG +35% | BLINK", Design.Palette.Bronze400),
                new("set_crossroads", "Crossroads Traveler [ผู้เดินทางแยกทิศ]", "set", 3, "SET: MOVE SPEED +20% | EXP +15%", Design.Palette.Info),
            },
            ["accessories"] = new()
            {
                new("acc_elf_silvercrest_capelet", "Silvercrest Capelet [ผ้าคลุมซิลเวอร์เครสต์]", "accessory", 3, "M.DEF +25 | CHARM +8", Design.Palette.Gold400,
                    "res://studio-cache/acc_elf_silvercrest_capelet.glb", AttachBone: "Spine", ManifestId: "acc:elf_silvercrest_capelet"),
            },
        };

        public void BindGrowthManager(MmorpgGrowthManager growth)
        {
            _growth = growth;
            EnsureRefineAndCardControls();
            RefreshGrowthDisplay();
        }

        public override void _Ready()
        {
            SetVisible(false);
            EnsurePreviewModel();

            if (CloseButton != null)
            {
                CloseButton.ThemeTypeVariation = Design.Variants.GhostButton;
                CloseButton.Pressed += Close;
            }

            if (ResetRotationBtn != null)
            {
                ResetRotationBtn.ThemeTypeVariation = Design.Variants.GhostButton;
                ResetRotationBtn.Pressed += () =>
                {
                    if (PreviewAvatar != null)
                    {
                        PreviewAvatar.Rotation = Vector3.Zero;
                    }
                };
            }

            // Wire touch drag on the 3D viewport area
            if (ViewportTouchArea != null)
            {
                ViewportTouchArea.GuiInput += @event =>
                {
                    if (@event is InputEventScreenDrag drag && PreviewAvatar != null)
                    {
                        PreviewAvatar.RotateY(drag.Relative.X * 0.015f);
                    }
                    else if (@event is InputEventMouseMotion mouse && mouse.ButtonMask == MouseButtonMask.Left && PreviewAvatar != null)
                    {
                        PreviewAvatar.RotateY(mouse.Relative.X * 0.015f);
                    }
                };
            }

            // Wire tabs
            WireTab(TabWeapons, "weapons");
            WireTab(TabArmor, "armor");
            WireTab(TabHair, "hair");
            WireTab(TabSets, "sets");

            // F-402 W1B: Create TabAccessories programmatically (parented to TabsRow)
            EnsureAccessoriesTabAndFaceControls();

            if (TryOnBtn != null)
            {
                TryOnBtn.ThemeTypeVariation = Design.Variants.GhostButton;
                TryOnBtn.Pressed += OnTryOnPressed;
            }

            if (EquipBtn != null)
            {
                EquipBtn.ThemeTypeVariation = Design.Variants.PrimaryButton;
                EquipBtn.Pressed += OnEquipPressed;
            }

            if (SelectedItemTitle != null)
            {
                SelectedItemTitle.AddThemeColorOverride("font_color", Design.Colors.TextPrimary);
            }

            if (SelectedItemStats != null)
            {
                SelectedItemStats.AddThemeColorOverride("font_color", Design.Colors.TextSecondary);
            }

            EnsureRefineAndCardControls();

            // Initial category
            SelectCategory("weapons");
        }

        /// <summary>
        /// A modular scene by manifest id when the id is registered (content-addressed <c>studio-pull</c> hashes), else the
        /// local pilot cache path. A registered id whose scene does not load yields null, never the capsule or the knight.
        /// </summary>
        public static PackedScene? ResolvePart(string? manifestId, string? pilotPath, out string source, AssetRegistry? registry = null)
        {
            registry ??= AssetRegistry.Instance;
            if (manifestId != null && registry != null && registry.IsRegistered(manifestId))
            {
                source = manifestId;
                PackedScene scene = registry.Resolve(manifestId, out ResolveTier tier);
                return tier == ResolveTier.Capsule ? null : scene;
            }
            source = pilotPath ?? "";
            return pilotPath != null && ResourceLoader.Exists(pilotPath) ? ResourceLoader.Load<PackedScene>(pilotPath) : null;
        }

        /// <summary>The modular elf base (manifest, then pilot cache); the pulled maro folk girl only when neither loads, with a warning.</summary>
        public static PackedScene? ResolveBaseScene(out string source)
        {
            PackedScene? scene = ResolvePart(PilotBaseManifestId, PilotBaseScenePath, out source);
            if (scene != null)
                return scene;
            GD.PushWarning($"[Wardrobe] modular base '{source}' is not pulled (node scripts/studio-pull.mjs); preview falls back to {FallbackBaseScenePath}.");
            source = FallbackBaseScenePath;
            return ResourceLoader.Load<PackedScene>(FallbackBaseScenePath);
        }

        /// <summary>Instances the preview character at runtime: the modular elf base when pulled, else the maro folk girl.</summary>
        private void EnsurePreviewModel()
        {
            if (PreviewAvatar == null || PreviewAvatar.GetNodeOrNull(PreviewModelName) != null)
                return;
            if (ResolveBaseScene(out string source)?.Instantiate() is not Node3D model)
            {
                GD.PushWarning($"[Wardrobe] preview character '{source}' did not instance a Node3D.");
                return;
            }
            model.Name = PreviewModelName;
            PreviewAvatar.AddChild(model);
            EntityView.ApplyAnimeToonShading(model, EntityKind.Player);
        }

        private void EnsureRefineAndCardControls()
        {
            if (_refineBtn != null || EquipBtn == null)
                return;

            var buttonParent = EquipBtn.GetParent();
            if (buttonParent != null)
            {
                _refineBtn = new Button
                {
                    Name = "RefineWeaponBtn",
                    Text = "⚒ Refine +1",
                    CustomMinimumSize = new Vector2(118, 38),
                    ThemeTypeVariation = Design.Variants.PrimaryButton
                };
                _refineBtn.Pressed += OnRefinePressed;
                buttonParent.AddChild(_refineBtn);

                _socketCardBtn = new Button
                {
                    Name = "SocketCardBtn",
                    Text = "🃏 Socket Card",
                    CustomMinimumSize = new Vector2(124, 38),
                    ThemeTypeVariation = Design.Variants.GhostButton
                };
                _socketCardBtn.Pressed += OnSocketCardPressed;
                buttonParent.AddChild(_socketCardBtn);
            }

            if (SelectedItemStats?.GetParent() is Control infoParent && _growthSummaryLabel == null)
            {
                _growthSummaryLabel = new Label
                {
                    Name = "GrowthSummaryLabel",
                    AutowrapMode = TextServer.AutowrapMode.WordSmart
                };
                _growthSummaryLabel.AddThemeColorOverride("font_color", Design.Palette.Gold400);
                _growthSummaryLabel.AddThemeFontSizeOverride("font_size", 12);
                infoParent.AddChild(_growthSummaryLabel);
            }
        }

        private void EnsureAccessoriesTabAndFaceControls()
        {
            if (_tabAccessories != null || TabWeapons == null)
                return;

            var tabsRow = TabWeapons.GetParent();
            if (tabsRow == null)
                return;

            // Create TabAccessories programmatically
            _tabAccessories = new Button
            {
                Name = "TabAccessories",
                Text = "Accessories",
                CustomMinimumSize = new Vector2(90, 32),
                ThemeTypeVariation = Design.Variants.GhostButton
            };
            WireTab(_tabAccessories, "accessories");
            tabsRow.AddChild(_tabAccessories);

            // F-402 W1B: Create Eye Color, Heterochromia, and Eyebrow controls programmatically
            if (SelectedItemStats?.GetParent() is Control infoParent)
            {
                // Eye Color picker
                var eyeColorRow = new HBoxContainer { Name = "EyeColorRow" };
                eyeColorRow.AddChild(new Label { Text = "Eye Color:", CustomMinimumSize = new Vector2(80, 24) });
                _eyeColorPicker = new OptionButton { Name = "EyeColorPicker", CustomMinimumSize = new Vector2(100, 28) };
                for (int i = 0; i < CharacterCustomization.EyeColorPresets.Count; i++)
                    _eyeColorPicker.AddItem(CharacterCustomization.EyeColorPresets[i].Name, i);
                _eyeColorPicker.Selected = 0;
                _eyeColorPicker.ItemSelected += idx => ApplyEyeColorFromPickers();
                eyeColorRow.AddChild(_eyeColorPicker);
                infoParent.AddChild(eyeColorRow);

                // Heterochromia toggle + right eye picker
                var heteroRow = new HBoxContainer { Name = "HeteroRow" };
                _heterochromiaToggle = new CheckButton { Name = "HeteroToggle", Text = "Heterochromia", ButtonPressed = false };
                _heterochromiaToggle.Toggled += on =>
                {
                    if (_eyeColorRightPicker != null)
                        _eyeColorRightPicker.Visible = on;
                    ApplyEyeColorFromPickers();
                };
                heteroRow.AddChild(_heterochromiaToggle);

                _eyeColorRightPicker = new OptionButton { Name = "EyeColorRightPicker", CustomMinimumSize = new Vector2(100, 28), Visible = false };
                for (int i = 0; i < CharacterCustomization.EyeColorPresets.Count; i++)
                    _eyeColorRightPicker.AddItem(CharacterCustomization.EyeColorPresets[i].Name, i);
                _eyeColorRightPicker.Selected = 4; // Ruby Red for heterochromia default
                _eyeColorRightPicker.ItemSelected += idx => ApplyEyeColorFromPickers();
                heteroRow.AddChild(_eyeColorRightPicker);
                infoParent.AddChild(heteroRow);

                // Eyebrow shape picker
                var browRow = new HBoxContainer { Name = "EyebrowRow" };
                browRow.AddChild(new Label { Text = "Eyebrow:", CustomMinimumSize = new Vector2(80, 24) });
                _eyebrowPicker = new OptionButton { Name = "EyebrowPicker", CustomMinimumSize = new Vector2(100, 28) };
                for (int i = 0; i < CharacterCustomization.EyebrowPresets.Count; i++)
                    _eyebrowPicker.AddItem(CharacterCustomization.EyebrowPresets[i].Name, i);
                _eyebrowPicker.Selected = 0;
                _eyebrowPicker.ItemSelected += idx =>
                {
                    if (idx >= 0 && idx < CharacterCustomization.EyebrowPresets.Count)
                    {
                        _cachedEyebrowPath = CharacterCustomization.EyebrowPresets[(int)idx].Path;
                        SetEyebrowOverlay(_cachedEyebrowPath, _cachedEyebrowTint);
                    }
                };
                browRow.AddChild(_eyebrowPicker);
                infoParent.AddChild(browRow);
            }
        }

        private void ApplyEyeColorFromPickers()
        {
            if (_eyeColorPicker == null)
                return;
            int leftIdx = _eyeColorPicker.Selected;
            if (leftIdx < 0 || leftIdx >= CharacterCustomization.EyeColorPresets.Count)
                return;
            _cachedEyeColorLeft = CharacterCustomization.EyeColorPresets[leftIdx].Color;

            if (_heterochromiaToggle?.ButtonPressed == true && _eyeColorRightPicker != null)
            {
                int rightIdx = _eyeColorRightPicker.Selected;
                if (rightIdx >= 0 && rightIdx < CharacterCustomization.EyeColorPresets.Count)
                    _cachedEyeColorRight = CharacterCustomization.EyeColorPresets[rightIdx].Color;
            }
            else
            {
                _cachedEyeColorRight = null;
            }

            SetEyeColor(_cachedEyeColorLeft, _cachedEyeColorRight);
        }

        public void ReapplyFaceCustomization(Node? target = null)
        {
            Node? avatar = target ?? PreviewAvatar;
            CharacterCustomization.SetEyeColor(avatar, _cachedEyeColorLeft, _cachedEyeColorRight);
            if (!string.IsNullOrEmpty(_cachedEyebrowPath))
            {
                Texture2D? overlay = ResourceLoader.Exists(_cachedEyebrowPath) ? GD.Load<Texture2D>(_cachedEyebrowPath) : null;
                CharacterCustomization.SetEyebrowOverlay(avatar, overlay, _cachedEyebrowTint);
            }
        }

        private void OnRefinePressed()
        {
            if (_growth == null) return;
            _growth.AttemptRefineWeapon(out string msg);
            RefreshGrowthDisplay();
            OnTryOnPressed();
            GrowthActionTriggered?.Invoke(msg);
        }

        private void OnSocketCardPressed()
        {
            if (_growth == null) return;
            _growth.CycleNextSocketedCard(out string msg);
            RefreshGrowthDisplay();
            OnTryOnPressed();
            GrowthActionTriggered?.Invoke(msg);
        }

        public void RefreshGrowthDisplay()
        {
            if (_growth == null) return;
            if (_refineBtn != null)
            {
                int ratePct = _growth.NextRefineSuccessRateBps / 100;
                _refineBtn.Text = _growth.WeaponRefineLevel >= 15
                    ? "⚒ MAX +15"
                    : $"⚒ Refine +{_growth.WeaponRefineLevel + 1} ({ratePct}%)";
            }
            if (_growthSummaryLabel != null)
            {
                _growthSummaryLabel.Text = _growth.FormatGrowthSummaryLine();
            }
            if (_selectedItemId != null && CatalogItems.TryGetValue(_activeCategory, out var items))
            {
                var item = items.Find(i => i.Id == _selectedItemId);
                if (item != null)
                    SelectItem(item);
            }
        }

        private void WireTab(Button? btn, string category)
        {
            if (btn == null) return;
            btn.Pressed += () => SelectCategory(category);
        }

        public void SelectCategory(string category)
        {
            _activeCategory = category;
            HighlightTab(TabWeapons, category == "weapons");
            HighlightTab(TabArmor, category == "armor");
            HighlightTab(TabHair, category == "hair");
            HighlightTab(TabSets, category == "sets");
            HighlightTab(_tabAccessories, category == "accessories");

            PopulateItems();
        }

        private void HighlightTab(Button? btn, bool active)
        {
            if (btn == null) return;
            btn.ThemeTypeVariation = active ? Design.Variants.PrimaryButton : Design.Variants.GhostButton;
        }

        private void PopulateItems()
        {
            if (ItemGrid == null) return;

            foreach (Node child in ItemGrid.GetChildren())
            {
                child.QueueFree();
            }

            if (!CatalogItems.TryGetValue(_activeCategory, out var items)) return;

            foreach (var item in items)
            {
                var card = CreateItemCard(item);
                ItemGrid.AddChild(card);
            }

            if (items.Count > 0)
            {
                SelectItem(items[0]);
            }
        }

        private Control CreateItemCard(WardrobeItem item)
        {
            var btn = new Button
            {
                CustomMinimumSize = new Vector2(96, 110),
                Text = $"\n\n\n{item.Name.Split('[')[0].Trim()}\n{GetRarityStars(item.Rarity)}",
                ClipText = true,
            };

            // Joymify rarity border styling
            var rarityTier = (Design.Rarity)Math.Clamp(item.Rarity - 1, 0, 4);
            Color borderColor = Design.RarityColor(rarityTier);

            var style = new StyleBoxFlat
            {
                BgColor = Design.Colors.Well,
                CornerRadiusTopLeft = Design.Radius.R2,
                CornerRadiusTopRight = Design.Radius.R2,
                CornerRadiusBottomRight = Design.Radius.R2,
                CornerRadiusBottomLeft = Design.Radius.R2,
                BorderWidthLeft = 2,
                BorderWidthTop = 2,
                BorderWidthRight = 2,
                BorderWidthBottom = 2,
                BorderColor = borderColor,
                ContentMarginLeft = Design.Space.S2,
                ContentMarginRight = Design.Space.S2,
                ContentMarginTop = Design.Space.S2,
                ContentMarginBottom = Design.Space.S2,
            };
            btn.AddThemeStyleboxOverride("normal", style);
            btn.AddThemeColorOverride("font_color", Design.Colors.TextPrimary);

            // Icon preview swatch
            var swatch = new ColorRect
            {
                CustomMinimumSize = new Vector2(40, 40),
                Color = item.ColorTint,
                MouseFilter = MouseFilterEnum.Ignore,
            };
            swatch.SetAnchorsPreset(LayoutPreset.TopWide);
            swatch.OffsetTop = 10;
            swatch.OffsetLeft = 28;
            swatch.OffsetRight = -28;
            swatch.OffsetBottom = 50;
            btn.AddChild(swatch);

            btn.Pressed += () => SelectItem(item);
            return btn;
        }

        private void SelectItem(WardrobeItem item)
        {
            _selectedItemId = item.Id;

            string refinePrefix = (_growth != null && _growth.WeaponRefineLevel > 0 && item.Slot == "weapon")
                ? $"+{_growth.WeaponRefineLevel} "
                : "";

            if (SelectedItemTitle != null)
            {
                SelectedItemTitle.Text = $"{refinePrefix}{item.Name}";
            }

            if (SelectedItemStats != null)
            {
                string cardTag = "";
                if (_growth != null)
                {
                    if (item.Slot == "weapon" && !string.IsNullOrEmpty(_growth.SocketedWeaponCardId))
                        cardTag = $" | Card: {_growth.ActiveWeaponCardName}";
                    else if (item.Slot == "armor" && !string.IsNullOrEmpty(_growth.SocketedArmorCardId))
                        cardTag = $" | Card: {_growth.ActiveArmorCardName}";
                }
                SelectedItemStats.Text = $"Slot: {item.Slot.ToUpper()} | {item.Stats}{cardTag}";
            }
        }

        private void OnTryOnPressed()
        {
            if (_selectedItemId == null || PreviewAvatar == null) return;

            AttachEquipmentToAvatar(PreviewAvatar, _selectedItemId);
            ReapplyFaceCustomization();

            // Visual feedback: animate avatar scale bounce to show try-on
            var tween = CreateTween();
            tween.TweenProperty(PreviewAvatar, "scale", new Vector3(1.15f, 0.9f, 1.15f), 0.1);
            tween.TweenProperty(PreviewAvatar, "scale", Vector3.One, 0.15);
        }

        private void OnEquipPressed()
        {
            if (_selectedItemId == null) return;

            if (CatalogItems.TryGetValue(_activeCategory, out var items))
            {
                var item = items.Find(i => i.Id == _selectedItemId);
                if (item != null)
                {
                    _equippedSlots[item.Slot] = item.Id;
                    GD.Print($"[Wardrobe] Successfully equipped {item.Name} into slot {item.Slot}!");
                    EmitSignal(SignalName.ItemEquipped, item.Slot, item.Id);

                    OnTryOnPressed();
                }
            }
        }

        /// <summary>
        /// Equips a wardrobe item on the target avatar: weapons go to the right-hand <see cref="WeaponSocket"/>;
        /// armor/hair items with a modular part scene go through <see cref="ModularAvatarAssembler"/> (outfit skin rebind
        /// or <c>BoneAttachment3D</c> accessory). Tint-only items change nothing. Works identically on both the
        /// SubViewport PreviewAvatar and the live World PlayerAvatar.
        /// </summary>
        public static void AttachEquipmentToAvatar(Node3D avatarRoot, string itemId)
        {
            if (avatarRoot == null || !GodotObject.IsInstanceValid(avatarRoot))
                return;

            if (itemId.StartsWith("weapon:", StringComparison.Ordinal))
            {
                new WeaponSocket(avatarRoot).EquipByManifestId(itemId);
                return;
            }
            if (WeaponKeys.TryGetValue(itemId, out string? weaponKey))
            {
                new WeaponSocket(avatarRoot).EquipByKey(weaponKey);
                return;
            }

            WardrobeItem? item = FindItem(itemId);
            if (item == null)
                return;
            if (item.AssetPath == null && item.ManifestId == null)
            {
                avatarRoot.GetNodeOrNull<ModularAvatarAssembler>(ModularAvatarAssembler.NodeName)?.Unequip(item.Slot);
                return;
            }
            PackedScene? part = ResolvePart(item.ManifestId, item.AssetPath, out string source);
            if (part == null)
            {
                string why = $"[Wardrobe] modular part '{source}' did not load (pull it: node scripts/studio-pull.mjs); {item.Name} stays tint-only.";
                if (source == item.ManifestId)
                    GD.PushWarning(why);
                else
                    GD.Print(why);
                return;
            }

            ModularAvatarAssembler? assembler = ModularAvatarAssembler.For(avatarRoot);
            if (assembler == null)
            {
                GD.PushWarning($"[Wardrobe] cannot equip '{itemId}': avatar has no Skeleton3D.");
                return;
            }

            string[] hide = item.HideBodyRegions ?? Array.Empty<string>();
            bool equipped = item.AttachBone != null
                ? assembler.EquipAccessory(item.Slot, part, item.AttachBone, hide)
                : assembler.EquipOutfit(item.Slot, part, hide);
            if (!equipped)
                GD.PushWarning($"[Wardrobe] '{itemId}' rejected: {assembler.LastError}");
        }

        private static WardrobeItem? FindItem(string itemId)
        {
            foreach (List<WardrobeItem> items in CatalogItems.Values)
            {
                WardrobeItem? hit = items.Find(i => i.Id == itemId);
                if (hit != null)
                    return hit;
            }
            return null;
        }

        private static string GetRarityStars(int rarity) => rarity switch
        {
            1 => "★☆☆☆",
            2 => "★★☆☆",
            3 => "★★★☆",
            4 => "★★★★",
            _ => "★☆☆☆",
        };

        public void SetEyeColor(Color left, Color? right = null)
        {
            _cachedEyeColorLeft = left;
            _cachedEyeColorRight = right;
            CharacterCustomization.SetEyeColor(PreviewAvatar, left, right);
            EyeColorChanged?.Invoke(left, right);
        }

        public void SetEyebrowOverlay(string? presetPath, Color? tint = null)
        {
            _cachedEyebrowPath = presetPath;
            _cachedEyebrowTint = tint ?? _cachedEyebrowTint;
            Texture2D? overlay = string.IsNullOrEmpty(presetPath) ? null :
                ResourceLoader.Exists(presetPath) ? GD.Load<Texture2D>(presetPath) : null;
            CharacterCustomization.SetEyebrowOverlay(PreviewAvatar, overlay, tint);
            EyebrowOverlayChanged?.Invoke(overlay, tint);
        }

        /// <summary>Records what the hero wears, so the preview opens with the same look. Equip writes the same record.</summary>
        public void SetWorn(string slot, string itemId) => _equippedSlots[slot] = itemId;

        /// <summary>Preview = what is worn. Also drops anything that was only tried on.</summary>
        private void ShowWornOnPreview()
        {
            if (PreviewAvatar == null)
                return;
            foreach (string slot in new[] { "armor", "hair", "accessory" })
            {
                if (!_equippedSlots.ContainsKey(slot))
                    ModularAvatarAssembler.For(PreviewAvatar)?.Unequip(slot);
            }
            if (!_equippedSlots.ContainsKey("weapon"))
                new WeaponSocket(PreviewAvatar).Unequip();
            foreach (string itemId in _equippedSlots.Values)
                AttachEquipmentToAvatar(PreviewAvatar, itemId);
            EntityView.ApplyAnimeToonShading(PreviewAvatar, EntityKind.Player);
            ReapplyFaceCustomization();
            PlayPreviewIdle();
        }

        // The elf base ships no clips of its own: without a controller it stays in its bind pose.
        private void PlayPreviewIdle()
        {
            if (_previewAnim == null && PreviewAvatar.GetNodeOrNull<Node3D>(PreviewModelName) is { } model)
            {
                _previewAnim = new AnimationController(model,
                    AssetRegistry.Instance?.ResolveAnimOverrides(HeroAssembly.Body),
                    AssetRegistry.Instance?.ResolveAnimVariants(HeroAssembly.Body));
            }
            _previewAnim?.Update(isAlive: true, velocity: Vector3.Zero);
        }

        public void Open()
        {
            ShowWornOnPreview();
            RefreshGrowthDisplay();
            SetVisible(true);
            MetaGateway.CapturesInput = true;
        }

        public void Close()
        {
            SetVisible(false);
            MetaGateway.CapturesInput = false;
            EmitSignal(SignalName.ModalClosed);
        }
    }
}
