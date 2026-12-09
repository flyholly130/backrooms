"""
THE BACKROOMS - Escape
元コード（レイキャスティング探索）を元に、ゲームとして完成させた版。

追加・修正した点:
- タイトル / クリア / ゲームオーバーの画面遷移
- A/D を「回転」から「左右移動（ストレイフ）」に変更し、HUD表記と一致させた
  （回転は ←→ キー）
- 鍵が壁の中にあって取れなかった配置バグを修正
- 鍵を2つ集めたら「脱出口へ行く」目的に変更（取るだけではクリアにならない）
- 追いかけてくる Entity（敵）を追加。触れられるとゲームオーバー
- バッテリーが 0 になってもゲームオーバーになるようにした
  （元コードでは暗くなるだけだった）

操作:
  W/S または ↑/↓ : 前進 / 後退
  A/D             : 左右移動
  ←/→             : 回転
  SHIFT           : ダッシュ
  C               : しゃがみ
  SPACE           : ジャンプ
  ENTER           : スタート
  R               : リスタート（クリア / ゲームオーバー時）
  Q               : 終了

スマホ（タッチ）/ マウス:
  左下スティック  : 上下=前進/後退、左右=回転（1本指で移動と視点を同時に操作）
  TURN/STRFボタン : スティック左右の役割を「回転」「左右移動」で切替
  ドラッグ        : 回転（細かい視点調整用）
  JUMPボタン      : ジャンプ（タップ）
  RUNボタン       : ダッシュ（タップでON/OFF）
  CRCHボタン      : しゃがみ（タップでON/OFF）
  画面タップ      : スタート / リスタート

ゲームパッド（GAMEPAD1）:
  左スティック    : 移動（アナログ）
  右スティック左右: 回転（アナログ）
  十字キー        : 移動
  A               : ジャンプ / スタート / リスタート
  B（押し続け）   : しゃがみ
  LB / RB / X     : ダッシュ（押し続け）
  START           : スタート / リスタート
  BACK            : 終了
"""

import pyxel
from collections import deque

SCREEN_W = 320
SCREEN_H = 240
TEX_SIZE = 64

# 色そのものを暗くしたパレット（黒の網々＝ディザには頼らない）
BACKROOMS_PALETTE = [
    0x100C04,  # 0: 深い闇・影
    0x261E0B,  # 1: 暗い影
    0x32250C,  # 2: 暗い床・幅木
    0x473915,  # 3: 湿ったカーペット（暗め）
    0x5A481B,  # 4: 湿ったカーペット（基本）
    0x6E5921,  # 5: 汚れた壁紙・シミ
    0x7E6625,  # 6: 黄色い壁紙（中間）
    0x8F752D,  # 7: 黄色い壁紙（基本）
    0xA38E49,  # 8: 黄色い壁紙（ハイライト）
    0x585239,  # 9: 天井タイル（暗め）
    0x6E684E,  # 10: 天井タイル（明るめ）
    0xAEA374,  # 11: 蛍光灯
    0xE8E8E8,  # 12: 白・UI文字
    0x631414,  # 13: 警告・赤系
    0x922020,  # 14: 警告・鮮赤
    0x280D0D,  # 15: 暗赤
]

# 距離シェーディング用: テクスチャ色 → 暗い色への置き換え表（ディザの代わり）
SHADE_MAPS = [
    {},  # 0: 近い（そのまま）
    {8: 7, 7: 6, 6: 5, 5: 3, 11: 10, 2: 2},   # 1: 少し暗い
    {8: 6, 7: 5, 6: 3, 5: 2, 11: 9, 2: 1},     # 2: 暗い
    {8: 3, 7: 2, 6: 2, 5: 1, 11: 2, 2: 1},     # 3: かなり暗い
]
FLOOR_SHADES = [4, 3, 2, 1, 0]  # 床の距離バンド色（近い→遠い）

EXIT_POS = (14.5, 13.5)  # 脱出口の位置（鍵を2つ集めると開く）

# ---- フロア（階層）設定 ----
FLOOR_COUNT = 3
ENTITY_SPEED_MULT = [1.0, 1.3, 1.6]  # フロアごとのEntity速度倍率
BASE_START = (1.5, 1.5, 0)           # (x, y, angle)
BASE_ENTITY = (14.5, 7.5)
BASE_ITEMS = [
    (5.5, 1.5, "battery"),
    (1.5, 11.5, "battery"),
    (9.5, 11.5, "battery"),
    (13.5, 5.5, "battery"),
    (5.5, 8.5, "key"),
    (11.5, 1.5, "key"),
]
MAP_W = 16
MAP_H = 15


def transform_point(x, y, floor):
    """フロアごとのマップ反転に合わせて座標を変換する（到達可能性は保たれる）"""
    if floor == 2:
        return (MAP_W - x, y)   # 左右反転
    if floor == 3:
        return (x, MAP_H - y)   # 上下反転
    return (x, y)


def transform_angle(a, floor):
    if floor == 2:
        return (180 - a) % 360
    if floor == 3:
        return (-a) % 360
    return a


def transform_grid(grid, floor):
    if floor == 2:
        return [list(reversed(row)) for row in grid]
    if floor == 3:
        return [list(row) for row in reversed(grid)]
    return [list(row) for row in grid]


def _pad_axis(axis):
    """ゲームパッドの軸入力を -1.0〜1.0 で返す（デッドゾーン 0.25 付き）"""
    v = pyxel.btnv(axis) / 32767
    return 0.0 if abs(v) < 0.25 else v


BASE_GRID = [
            [1, 1, 1, 2, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1],
            [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1],
            [1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 1, 1, 0, 1],
            [2, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 2],
            [1, 0, 1, 0, 1, 1, 1, 1, 1, 0, 1, 1, 0, 1, 0, 1],
            [1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
            [1, 1, 1, 0, 1, 0, 1, 2, 1, 0, 1, 1, 1, 1, 0, 1],
            [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1],
            [1, 0, 1, 1, 1, 0, 1, 0, 1, 0, 1, 0, 1, 1, 0, 1],
            [2, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 2],
            [1, 0, 1, 0, 1, 1, 1, 0, 1, 1, 1, 0, 1, 0, 1, 1],
            [1, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1],
            [1, 0, 1, 1, 1, 0, 1, 1, 1, 0, 1, 0, 1, 1, 0, 1],
            [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1],
            [1, 1, 1, 2, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1],
        ]


class Map:
    """迷路データとテクスチャを管理するクラス（フロアごとに反転バリエーション）"""

    def __init__(self, floor=1):
        self.grid = transform_grid(BASE_GRID, floor)
        self.height = len(self.grid)
        self.width = len(self.grid[0])
        self._generate_textures()

    def _generate_textures(self):
        img = pyxel.images[0]
        for y in range(TEX_SIZE):
            for x in range(TEX_SIZE):
                stain = pyxel.noise(x * 0.09, y * 0.09)
                stripe = (x % 8 == 0) or (x % 16 in (2, 3))

                if y < 4 or y >= TEX_SIZE - 6:
                    col = 2
                elif stain < -0.3:
                    col = 5
                elif stripe:
                    col = 6
                elif stain > 0.4:
                    col = 8
                else:
                    col = 7

                img.pset(x, y, col)
                if 6 <= y <= 11 and 12 <= x <= 51:
                    img.pset(x + TEX_SIZE, y, 11)
                elif (y in (4, 5, 12, 13)) and 10 <= x <= 53:
                    img.pset(x + TEX_SIZE, y, 5)
                else:
                    img.pset(x + TEX_SIZE, y, col)

    def get_cell(self, x, y):
        ix, iy = int(x), int(y)
        if 0 <= iy < self.height and 0 <= ix < self.width:
            return self.grid[iy][ix]
        return 1

    def is_free(self, x, y, margin=0.25):
        """プレイヤー/敵が (x, y) に立てるか（四隅で判定）"""
        for cx in (x - margin, x + margin):
            for cy in (y - margin, y + margin):
                if self.get_cell(cx, cy) != 0:
                    return False
        return True

    def find_path(self, sx, sy, tx, ty):
        """BFSで (sx,sy) から (tx,ty) への経路（セル座標のリスト）を返す"""
        start = (int(sx), int(sy))
        goal = (int(tx), int(ty))
        if start == goal:
            return [goal]
        prev = {start: None}
        q = deque([start])
        while q:
            cx, cy = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in prev:
                    continue
                if self.get_cell(nx, ny) != 0:
                    continue
                prev[(nx, ny)] = (cx, cy)
                if (nx, ny) == goal:
                    path = [goal]
                    cur = goal
                    while prev[cur] is not None:
                        cur = prev[cur]
                        path.append(cur)
                    path.reverse()
                    return path
                q.append((nx, ny))
        return []


class Item:
    def __init__(self, x, y, item_type):
        self.x = x
        self.y = y
        self.type = item_type  # "battery" または "key"
        self.collected = False


class Player:
    def __init__(self, x, y, angle=0):
        self.x = x
        self.y = y
        self.angle = angle
        self.walk_timer = 0
        self.bob_offset = 0.0
        self.is_moving = False
        self.battery = 100.0
        self.keys = 0
        self.base_height = 0.32
        self.z = self.base_height
        self.vz = 0.0
        self.is_grounded = True

    def update(self, game_map, touch=None):
        self.is_moving = False
        rot_speed = 3.0
        move_speed = 0.045

        is_crouching = pyxel.btn(pyxel.KEY_C) or pyxel.btn(pyxel.GAMEPAD1_BUTTON_B) or (touch is not None and touch.crouch_toggle)
        target_height = -0.05 if is_crouching else self.base_height
        if is_crouching:
            move_speed = 0.026

        # 回転は ←→（A/D は左右移動に使う）
        if pyxel.btn(pyxel.KEY_LEFT):
            self.angle = (self.angle - rot_speed) % 360
        if pyxel.btn(pyxel.KEY_RIGHT):
            self.angle = (self.angle + rot_speed) % 360
        # ゲームパッド右スティックで回転（倒し具合で速さが変わる）
        rx = _pad_axis(pyxel.GAMEPAD1_AXIS_RIGHTX)
        if rx != 0.0:
            self.angle = (self.angle + rx * rot_speed) % 360

        # スマホ用: スティック以外の場所をドラッグすると回転（TouchControls経由）
        if touch is not None and touch.turn_dx != 0:
            self.angle = (self.angle + touch.turn_dx * 0.6) % 360

        run_pad = pyxel.btn(pyxel.GAMEPAD1_BUTTON_LEFTSHOULDER) or pyxel.btn(pyxel.GAMEPAD1_BUTTON_RIGHTSHOULDER) or pyxel.btn(pyxel.GAMEPAD1_BUTTON_X)
        run_touch = touch is not None and touch.run_toggle
        if not is_crouching and (pyxel.btn(pyxel.KEY_LSHIFT) or pyxel.btn(pyxel.KEY_RSHIFT) or run_pad or run_touch):
            move_speed = 0.075

        jump_pad = pyxel.btnp(pyxel.GAMEPAD1_BUTTON_A)
        jump_touch = touch is not None and touch.jump_edge
        if (pyxel.btnp(pyxel.KEY_SPACE) or jump_pad or jump_touch) and self.is_grounded and not is_crouching:
            self.vz = 0.055
            self.is_grounded = False

        if not self.is_grounded:
            self.z += self.vz
            self.vz -= 0.0045
            if self.z <= target_height:
                self.z = target_height
                self.vz = 0.0
                self.is_grounded = True
        else:
            self.z += (target_height - self.z) * 0.25

        fwd_x = pyxel.cos(self.angle)
        fwd_y = pyxel.sin(self.angle)
        # 右方向ベクトル（前方向を90度回転）
        right_x = pyxel.cos(self.angle + 90)
        right_y = pyxel.sin(self.angle + 90)

        mx = my = 0.0
        if pyxel.btn(pyxel.KEY_UP) or pyxel.btn(pyxel.KEY_W) or pyxel.btn(pyxel.GAMEPAD1_BUTTON_DPAD_UP):
            mx += fwd_x
            my += fwd_y
            self.is_moving = True
        if pyxel.btn(pyxel.KEY_DOWN) or pyxel.btn(pyxel.KEY_S) or pyxel.btn(pyxel.GAMEPAD1_BUTTON_DPAD_DOWN):
            mx -= fwd_x
            my -= fwd_y
            self.is_moving = True
        if pyxel.btn(pyxel.KEY_D) or pyxel.btn(pyxel.GAMEPAD1_BUTTON_DPAD_RIGHT):
            mx += right_x
            my += right_y
            self.is_moving = True
        if pyxel.btn(pyxel.KEY_A) or pyxel.btn(pyxel.GAMEPAD1_BUTTON_DPAD_LEFT):
            mx -= right_x
            my -= right_y
            self.is_moving = True

        # ゲームパッド左スティック（アナログ: 倒し具合で速さが変わる）
        ax = _pad_axis(pyxel.GAMEPAD1_AXIS_LEFTX)
        ay = _pad_axis(pyxel.GAMEPAD1_AXIS_LEFTY)
        if ax != 0.0 or ay != 0.0:
            mx += right_x * ax - fwd_x * ay
            my += right_y * ax - fwd_y * ay
            self.is_moving = True

        # スマホ用バーチャルスティック（1本で移動と視点を同時に操作する）
        if touch is not None and (touch.stick_x != 0.0 or touch.stick_y != 0.0):
            if touch.stick_mode == "turn":
                # 左右=回転、上下=前進/後退（斜め入力で進みながら曲がれる）
                self.angle = (self.angle + touch.stick_x * rot_speed) % 360
                # 回転後の向きで進むため、前方向を取り直す
                fwd_x = pyxel.cos(self.angle)
                fwd_y = pyxel.sin(self.angle)
                right_x = pyxel.cos(self.angle + 90)
                right_y = pyxel.sin(self.angle + 90)
                if touch.stick_y != 0.0:
                    mx += -fwd_x * touch.stick_y
                    my += -fwd_y * touch.stick_y
                    self.is_moving = True
            else:
                # strafeモード: 左右=左右移動（従来方式）
                mx += right_x * touch.stick_x - fwd_x * touch.stick_y
                my += right_y * touch.stick_x - fwd_y * touch.stick_y
                self.is_moving = True

        if self.is_moving:
            length = (mx * mx + my * my) ** 0.5
            if length > 0:
                speed_factor = min(1.0, length)
                mx = mx / length * move_speed * speed_factor
                my = my / length * move_speed * speed_factor
            next_x = self.x + mx
            next_y = self.y + my
            if game_map.is_free(next_x, self.y):
                self.x = next_x
            if game_map.is_free(self.x, next_y):
                self.y = next_y

        if self.is_moving and self.is_grounded:
            self.walk_timer += 14
            self.bob_offset = pyxel.sin(self.walk_timer) * (1.8 if is_crouching else 3.5)
            self.battery = max(0.0, self.battery - 0.015)
        else:
            self.bob_offset *= 0.8
            self.battery = max(0.0, self.battery - 0.003)


class Entity:
    """プレイヤーを追う存在。BFSで最短経路をたどる。"""

    def __init__(self, x, y, speed_mult=1.0):
        self.x = x
        self.y = y
        self.path = []
        self.repath_timer = 0
        self.speed_mult = speed_mult

    def update(self, game_map, player):
        # バッテリーが少ないほど速くなる（プレイヤーの速度低下に合わせて調整）
        speed = (0.024 if player.battery > 20 else 0.036) * self.speed_mult

        self.repath_timer -= 1
        if self.repath_timer <= 0 or not self.path:
            self.path = game_map.find_path(self.x, self.y, player.x, player.y)
            self.repath_timer = 20

        if len(self.path) >= 2:
            tx, ty = self.path[1][0] + 0.5, self.path[1][1] + 0.5
        else:
            tx, ty = player.x, player.y

        dx = tx - self.x
        dy = ty - self.y
        dist = (dx * dx + dy * dy) ** 0.5
        if dist > 0.01:
            nx = self.x + dx / dist * speed
            ny = self.y + dy / dist * speed
            if game_map.is_free(nx, self.y, margin=0.2):
                self.x = nx
            if game_map.is_free(self.x, ny, margin=0.2):
                self.y = ny

    def distance_to(self, player):
        return ((self.x - player.x) ** 2 + (self.y - player.y) ** 2) ** 0.5


class Camera:
    """レイキャスティング壁描画 ＋ アイテム / 脱出口 / Entity 描画"""

    def __init__(self, fov=64):
        self.fov = fov
        self.z_buffer = [0.0] * SCREEN_W

    @staticmethod
    def _shade_level(dist, side=0, is_dim=False, bonus=0):
        """距離 → シェード段階 0(明)〜3(暗)。ディザではなく色そのもので暗くする"""
        if dist < 2.5:
            level = 0
        elif dist < 4.5:
            level = 1
        elif dist < 7.5:
            level = 2
        else:
            level = 3
        if side == 1:
            level += 1
        if is_dim:
            level += 1
        level += bonus
        return min(3, level)

    def _project(self, player, wx, wy):
        """ワールド座標 → (画面X, 前方距離) 。後ろなら None"""
        rel_x = wx - player.x
        rel_y = wy - player.y
        p_cos = pyxel.cos(player.angle)
        p_sin = pyxel.sin(player.angle)
        center_z = rel_x * p_cos + rel_y * p_sin
        center_x = -rel_x * p_sin + rel_y * p_cos
        if center_z <= 0.2:
            return None
        fov_scale = (SCREEN_W / 2) / (pyxel.sin(self.fov / 2) / pyxel.cos(self.fov / 2))
        screen_x = int(SCREEN_W / 2 + (center_x / center_z) * fov_scale)
        return screen_x, center_z

    def render(self, player, game_map, items, entity, exit_open, exit_pos=None, shade_bonus=0):
        if exit_pos is None:
            exit_pos = EXIT_POS
        horizon = int(SCREEN_H // 2 + player.bob_offset)
        cam_z_offset = player.z * SCREEN_H

        flicker = pyxel.noise(pyxel.frame_count * 0.25, 0)
        is_light_dim = (flicker < -0.35) or (player.battery <= 0)

        # 天井（奥は暗く、手前は少し明るくの2バンド、ベタ塗り）
        h0 = max(0, horizon)
        pyxel.rect(0, 0, SCREEN_W, h0, 9 if is_light_dim else 10)
        if not is_light_dim and h0 > 4:
            pyxel.rect(0, 0, SCREEN_W, h0 // 2, 9)

        eye_scale = 0.5 + player.z
        floor_start = max(0, horizon)
        for y in range(floor_start, SCREEN_H):
            p = y - horizon
            if p <= 0:
                continue
            row_distance = (eye_scale * SCREEN_H) / p
            band = self._shade_level(row_distance, bonus=shade_bonus)
            idx = band + (1 if is_light_dim else 0)
            pyxel.rect(0, y, SCREEN_W, 1, FLOOR_SHADES[min(len(FLOOR_SHADES) - 1, idx)])

        for screen_x in range(SCREEN_W):
            ray_angle = (player.angle - self.fov / 2) + (screen_x / SCREEN_W) * self.fov
            ray_cos = pyxel.cos(ray_angle)
            ray_sin = pyxel.sin(ray_angle)

            map_x = int(player.x)
            map_y = int(player.y)

            delta_dist_x = abs(1 / ray_cos) if ray_cos != 0 else 1e30
            delta_dist_y = abs(1 / ray_sin) if ray_sin != 0 else 1e30

            if ray_cos < 0:
                step_x = -1
                side_dist_x = (player.x - map_x) * delta_dist_x
            else:
                step_x = 1
                side_dist_x = (map_x + 1.0 - player.x) * delta_dist_x

            if ray_sin < 0:
                step_y = -1
                side_dist_y = (player.y - map_y) * delta_dist_y
            else:
                step_y = 1
                side_dist_y = (map_y + 1.0 - player.y) * delta_dist_y

            hit_wall = 0
            side = 0
            while hit_wall == 0:
                if side_dist_x < side_dist_y:
                    side_dist_x += delta_dist_x
                    map_x += step_x
                    side = 0
                else:
                    side_dist_y += delta_dist_y
                    map_y += step_y
                    side = 1
                hit_wall = game_map.get_cell(map_x, map_y)

            if side == 0:
                perp_wall_dist = side_dist_x - delta_dist_x
                wall_x = player.y + perp_wall_dist * ray_sin
            else:
                perp_wall_dist = side_dist_y - delta_dist_y
                wall_x = player.x + perp_wall_dist * ray_cos

            perp_wall_dist = max(0.05, perp_wall_dist)
            self.z_buffer[screen_x] = perp_wall_dist

            wall_x -= int(wall_x)
            tex_u = int(wall_x * TEX_SIZE)
            if (side == 0 and ray_cos > 0) or (side == 1 and ray_sin < 0):
                tex_u = TEX_SIZE - tex_u - 1
            if hit_wall == 2:
                tex_u += TEX_SIZE

            line_height = int(SCREEN_H / perp_wall_dist)
            draw_start = int(-line_height / 2 + horizon + (cam_z_offset / perp_wall_dist))

            # 距離に応じてパレット置換で色そのものを暗くする（ディザなし）
            level = self._shade_level(perp_wall_dist, side=side, is_dim=is_light_dim, bonus=shade_bonus)
            for src, dst in SHADE_MAPS[level].items():
                pyxel.pal(src, dst)
            pyxel.blt(
                screen_x,
                draw_start,
                0,
                tex_u,
                0,
                1,
                TEX_SIZE,
                scale=line_height / TEX_SIZE,
            )
            pyxel.pal()

        # 遠いものから順に描くため、距離でソートしてビルボード描画
        billboards = []
        for item in items:
            if not item.collected:
                billboards.append(("item", item.x, item.y, item))
        billboards.append(("exit", exit_pos[0], exit_pos[1], exit_open))
        billboards.append(("entity", entity.x, entity.y, entity))
        billboards.sort(
            key=lambda b: -((b[1] - player.x) ** 2 + (b[2] - player.y) ** 2)
        )
        for kind, wx, wy, obj in billboards:
            if kind == "item":
                self._render_item(player, obj, horizon, cam_z_offset)
            elif kind == "exit":
                self._render_exit(player, horizon, cam_z_offset, obj, exit_pos)
            else:
                self._render_entity(player, obj, horizon, cam_z_offset)

    def _occluded(self, screen_x, dist):
        if 0 <= screen_x < SCREEN_W:
            return dist > self.z_buffer[screen_x]
        return True

    def _render_item(self, player, item, horizon, cam_z_offset):
        proj = self._project(player, item.x, item.y)
        if proj is None:
            return
        screen_x, center_z = proj
        if self._occluded(screen_x, center_z):
            return
        size = int(18 / center_z)
        if size < 3:
            return
        # ふわふわ上下に浮かせて見つけやすくする
        bob = int(pyxel.sin(pyxel.frame_count * 4 + int(item.x * 10 + item.y * 10)) * 2)
        sy = horizon + int((0.3 * SCREEN_H + cam_z_offset) / center_z) + bob

        if item.type == "battery":
            # バッテリー: 白い縦長の四角＋端子＋充電バー（丸ではない形にする）
            w = max(4, size // 2)
            h = max(6, size)
            x0 = screen_x - w // 2
            y0 = sy - h // 2
            pyxel.rect(x0 - 1, y0 - 1, w + 2, h + 2, 0)
            pyxel.rect(x0, y0, w, h, 12)                      # 本体（白）
            pyxel.rect(screen_x - max(1, w // 4), y0 - 3, max(2, w // 2), 3, 12)  # 端子
            pyxel.rect(x0 + 1, y0 + h // 3, max(1, w - 2), max(1, h // 3), 8)     # 充電バー（黄）
        else:
            # 鍵: 金色の「輪っか＋軸＋歯」の鍵シルエット（バッテリーと形で区別）
            r = max(3, size // 2)
            cx = screen_x - r // 2
            cy = sy - r // 2
            pyxel.circb(cx, cy, r, 8)
            pyxel.circb(cx, cy, max(1, r - 1), 8)
            # 軸（輪から右下へ）
            x1 = cx + r
            y1 = cy + r
            x2 = cx + r * 2
            y2 = cy + r * 2
            pyxel.line(x1, y1, x2, y2, 8)
            pyxel.line(x1 + 1, y1, x2 + 1, y2, 8)
            # 歯（軸の先に2本）
            pyxel.line(x2, y2, x2, y2 + max(2, r // 2), 8)
            pyxel.line(x2 - max(2, r // 2), y2 - max(2, r // 3), x2 - max(2, r // 2), y2, 8)

    def _render_exit(self, player, horizon, cam_z_offset, is_open, exit_pos):
        proj = self._project(player, exit_pos[0], exit_pos[1])
        if proj is None:
            return
        screen_x, center_z = proj
        if self._occluded(screen_x, center_z):
            return
        h = int(105 / center_z)
        w = max(4, int(45 / center_z))
        if h < 6:
            return
        top = horizon + int((0.3 * SCREEN_H + cam_z_offset) / center_z) - h
        col = 11 if is_open else 13  # 開: 明るい光 / 閉: 暗い赤
        pyxel.rect(screen_x - w // 2, top, w, h, col)
        pyxel.rectb(screen_x - w // 2, top, w, h, 12)

    def _render_entity(self, player, entity, horizon, cam_z_offset):
        proj = self._project(player, entity.x, entity.y)
        if proj is None:
            return
        screen_x, center_z = proj
        if self._occluded(screen_x, center_z):
            return
        h = int(132 / center_z)
        w = max(4, int(45 / center_z))
        if h < 8:
            return
        base = horizon + int((0.3 * SCREEN_H + cam_z_offset) / center_z)
        top = base - h
        cx = screen_x
        sway = int(pyxel.sin(pyxel.frame_count * 2 + int(entity.x * 20)) * max(1, w // 10))

        # 足元に落ちる楕円の影だけ（四角い背景は出さない）
        shadow_w = int(w * 1.5)
        shadow_h = max(2, h // 12)
        pyxel.elli(cx - shadow_w // 2, base - shadow_h // 2, shadow_w, shadow_h, 0)

        head_r = max(2, w // 3)
        head_y = top + head_r
        body_top = head_y + head_r // 2
        arm_w = max(1, w // 6)
        arm_len = int(h * 0.55)
        leg_top = top + int(h * 0.72)

        # 腕（左右に長く垂れ、ゆらゆら揺れる）
        pyxel.rect(cx - w // 2 - arm_w + sway, body_top, arm_w, arm_len, 0)
        pyxel.rect(cx + w // 2 - sway, body_top, arm_w, int(arm_len * 0.9), 0)

        # 体（裾がギザギザに裂けた黒い体）
        pyxel.rect(cx - w // 2, body_top, w, leg_top - body_top, 0)
        strip = max(1, w // 5)
        for i in range(5):
            tear = ((i * 37 + int(entity.y * 10)) % 4) / 3  # 0.0〜1.0
            tear_len = int(h * 0.28 * tear)
            sx = cx - w // 2 + i * strip
            pyxel.rect(sx, leg_top, min(strip, cx + w // 2 - sx), tear_len, 0)

        # 頭（少し縦長の楕円）
        pyxel.circ(cx + sway // 2, head_y, head_r, 0)
        pyxel.circ(cx + sway // 2, head_y + head_r // 3, head_r, 0)

        # 光る赤い目（外側ににじみ＋白い芯）
        eye_y = head_y
        eye_dx = max(1, head_r // 2)
        for ex in (cx + sway // 2 - eye_dx, cx + sway // 2 + eye_dx):
            pyxel.circ(ex, eye_y, max(1, head_r // 3), 13)
            pyxel.circ(ex, eye_y, max(1, head_r // 5), 14)
            if head_r >= 5:
                pyxel.pset(ex, eye_y, 12)

        # 口（ギザギザに開いた暗赤の口）
        mouth_w = max(2, head_r)
        mouth_y = head_y + head_r
        pyxel.rect(cx + sway // 2 - mouth_w // 2, mouth_y, mouth_w, max(1, head_r // 3), 15)
        if head_r >= 4:
            for i in range(0, mouth_w, 2):
                pyxel.pset(cx + sway // 2 - mouth_w // 2 + i, mouth_y, 12)

        if center_z < 3:
            pyxel.rectb(cx - w // 2, top, w, h, 14)


class TouchControls:
    """スマホ（タッチ）用バーチャルコントローラー。

    Pyxelではタッチがマウスとして届くので、mouse入力で実装する。
    PCでもマウスでそのまま使える。1本指前提のため、
    ダッシュとしゃがみはタップでON/OFFするトグル式にした。

    - 左下スティック: 移動＋回転（1本指で同時にできる方式）
        上下=前進/後退、左右=回転。MODEボタンで左右=左右移動に切替可
    - それ以外の場所をドラッグ: 回転（細かい視点調整用）
    - 右下ボタン: JUMP（タップ） / RUN（トグル） / CRCH=しゃがみ（トグル）
    - 画面タップ: タイトルのスタート / リスタートにも使う

    ※ Pyxelのタッチは1点のみ（マウス扱い）のため、ツインスティックは
      物理的に不可能。そのためスティック1本で移動と回転を兼ねる方式にした。
    """

    STICK_C = (44, SCREEN_H - 44)
    STICK_R = 30
    JUMP_C = (SCREEN_W - 44, SCREEN_H - 44)
    JUMP_R = 24
    RUN_C = (SCREEN_W - 106, SCREEN_H - 32)
    RUN_R = 16
    CROUCH_C = (SCREEN_W - 32, SCREEN_H - 106)
    CROUCH_R = 16
    MODE_C = (SCREEN_W - 32, 32)
    MODE_R = 15

    def __init__(self):
        self.enabled = False      # 一度でもタッチ/クリックしたらUIを表示
        self.mode = None          # None / "stick" / "turn" / "button"
        self.stick_x = 0.0        # -1.0〜1.0（右が+）
        self.stick_y = 0.0        # -1.0〜1.0（上が-、パッド軸と同じ向き）
        self.turn_dx = 0          # このフレームの回転ドラッグ量(px)
        self.jump_edge = False    # このフレームにJUMPがタップされたか
        self.tapped_edge = False  # このフレームにどこかがタップされたか
        self.run_toggle = False
        self.crouch_toggle = False
        self.stick_mode = "turn"  # "turn": スティック左右=回転 / "strafe": 左右=左右移動
        self._prev_pressed = False
        self._prev_x = 0

    @staticmethod
    def _inside(x, y, center, r):
        return (x - center[0]) ** 2 + (y - center[1]) ** 2 <= r * r

    def update(self):
        self.turn_dx = 0
        self.jump_edge = False
        self.tapped_edge = False

        pressed = pyxel.btn(pyxel.MOUSE_BUTTON_LEFT)
        mx, my = pyxel.mouse_x, pyxel.mouse_y

        if pressed and not self._prev_pressed:
            self.enabled = True
            self.tapped_edge = True
            if self._inside(mx, my, self.STICK_C, self.STICK_R + 16):
                self.mode = "stick"
            elif self._inside(mx, my, self.JUMP_C, self.JUMP_R + 6):
                self.jump_edge = True
                self.mode = "button"
            elif self._inside(mx, my, self.RUN_C, self.RUN_R + 6):
                self.run_toggle = not self.run_toggle
                self.mode = "button"
            elif self._inside(mx, my, self.CROUCH_C, self.CROUCH_R + 6):
                self.crouch_toggle = not self.crouch_toggle
                self.mode = "button"
            elif self._inside(mx, my, self.MODE_C, self.MODE_R + 6):
                self.stick_mode = "strafe" if self.stick_mode == "turn" else "turn"
                self.mode = "button"
            else:
                self.mode = "turn"
                self._prev_x = mx
        elif pressed and self._prev_pressed:
            if self.mode == "turn":
                self.turn_dx = mx - self._prev_x
                self._prev_x = mx

        if pressed and self.mode == "stick":
            dx = (mx - self.STICK_C[0]) / 26
            dy = (my - self.STICK_C[1]) / 26
            length = (dx * dx + dy * dy) ** 0.5
            if length > 1.0:
                dx /= length
                dy /= length
            self.stick_x = dx
            self.stick_y = dy
        else:
            self.stick_x = 0.0
            self.stick_y = 0.0

        if not pressed:
            self.mode = None
        self._prev_pressed = pressed

    def draw(self):
        if not self.enabled:
            return
        # スティック土台＋ノブ
        cx, cy = self.STICK_C
        pyxel.circ(cx, cy, self.STICK_R, 1)
        pyxel.circb(cx, cy, self.STICK_R, 10)
        kx = cx + int(self.stick_x * 18)
        ky = cy + int(self.stick_y * 18)
        pyxel.circ(kx, ky, 11, 3)
        pyxel.circb(kx, ky, 11, 10)

        self._draw_button(self.JUMP_C, self.JUMP_R, "JUMP", False)
        self._draw_button(self.RUN_C, self.RUN_R, "RUN", self.run_toggle)
        self._draw_button(self.CROUCH_C, self.CROUCH_R, "CRCH", self.crouch_toggle)
        self._draw_button(self.MODE_C, self.MODE_R, "TURN" if self.stick_mode == "turn" else "STRF", self.stick_mode == "strafe")

    @staticmethod
    def _draw_button(center, r, label, is_on):
        cx, cy = center
        pyxel.circ(cx, cy, r, 13 if is_on else 1)
        pyxel.circb(cx, cy, r, 14 if is_on else 10)
        pyxel.text(cx - len(label) * 2, cy - 3, label, 12)


class App:
    def __init__(self):
        pyxel.init(SCREEN_W, SCREEN_H, title="THE BACKROOMS - Escape", fps=60)
        pyxel.mouse(True)
        pyxel.colors[:] = BACKROOMS_PALETTE
        self.touch = TouchControls()
        # 簡単な効果音
        pyxel.sounds[0].set("c4", "p", "7", "n", 8)    # アイテム取得
        pyxel.sounds[1].set("c3e3g3", "t", "7", "n", 12)  # 鍵取得
        pyxel.sounds[2].set("c2", "s", "7", "f", 30)   # ゲームオーバー
        pyxel.sounds[3].set("c2", "t", "7", "n", 6)    # 心拍（接近演出）
        pyxel.sounds[4].set("g3c4e4g4", "t", "7", "n", 10)  # フロアクリア
        self.state = "title"  # title / play / next / clear / over
        self.camera = Camera(fov=64)
        self._hb_timer = 0
        self._hb_second = 0
        self.init_game()
        pyxel.run(self.update, self.draw)

    def init_game(self):
        self.play_frames = 0
        self.over_reason = ""
        self._hb_timer = 0
        self._hb_second = 0
        self.load_floor(1)

    def load_floor(self, floor, battery=None):
        """フロアを構築する。マップはフロアごとに反転し、配置も追従する"""
        self.floor = floor
        self.floor_frames = 0
        self.map = Map(floor=floor)
        sx, sy = transform_point(BASE_START[0], BASE_START[1], floor)
        self.player = Player(x=sx, y=sy, angle=transform_angle(BASE_START[2], floor))
        if battery is not None:
            self.player.battery = battery
        ex, ey = transform_point(BASE_ENTITY[0], BASE_ENTITY[1], floor)
        self.entity = Entity(x=ex, y=ey, speed_mult=ENTITY_SPEED_MULT[floor - 1])
        self.items = []
        for ix, iy, itype in BASE_ITEMS:
            tx, ty = transform_point(ix, iy, floor)
            self.items.append(Item(x=tx, y=ty, item_type=itype))
        self.exit_pos = transform_point(EXIT_POS[0], EXIT_POS[1], floor)
        if hasattr(self, "touch"):
            self.touch.run_toggle = False
            self.touch.crouch_toggle = False

    # ---------- update ----------
    def update(self):
        self.touch.update()

        if pyxel.btnp(pyxel.KEY_Q) or pyxel.btnp(pyxel.GAMEPAD1_BUTTON_BACK):
            pyxel.quit()

        pad_start = pyxel.btnp(pyxel.GAMEPAD1_BUTTON_START) or pyxel.btnp(pyxel.GAMEPAD1_BUTTON_A)

        if self.state == "title":
            if pyxel.btnp(pyxel.KEY_RETURN) or pyxel.btnp(pyxel.KEY_SPACE) or pad_start or self.touch.tapped_edge:
                self.init_game()
                self.state = "play"
            return

        if self.state in ("clear", "over"):
            if pyxel.btnp(pyxel.KEY_R) or pad_start or self.touch.tapped_edge:
                self.init_game()
                self.state = "play"
            return

        if self.state == "next":
            if pyxel.btnp(pyxel.KEY_RETURN) or pyxel.btnp(pyxel.KEY_SPACE) or pad_start or self.touch.tapped_edge:
                # バッテリーは少し回復して引き継ぐ
                battery = min(100.0, self.player.battery + 20.0)
                self.load_floor(self.floor + 1, battery=battery)
                self.state = "play"
            return

        # play
        self.play_frames += 1
        self.floor_frames += 1
        self.player.update(self.map, self.touch)
        # Entity は少し遅れて動き出す（開始直後の理不尽な接近を防ぐ）
        if self.floor_frames > 180:
            self.entity.update(self.map, self.player)
        self._update_heartbeat()

        for item in self.items:
            if not item.collected:
                dist = ((self.player.x - item.x) ** 2 + (self.player.y - item.y) ** 2) ** 0.5
                if dist < 0.4:
                    item.collected = True
                    if item.type == "battery":
                        self.player.battery = min(100.0, self.player.battery + 40.0)
                        pyxel.play(0, 0)
                    elif item.type == "key":
                        self.player.keys += 1
                        pyxel.play(0, 1)

        if self.entity.distance_to(self.player) < 0.45 and self.floor_frames > 180:
            self.state = "over"
            self.over_reason = "IT CAUGHT YOU"
            pyxel.play(0, 2)
            return

        if self.player.battery <= 0:
            self.state = "over"
            self.over_reason = "BATTERY DEAD"
            pyxel.play(0, 2)
            return

        if self.player.keys >= 2:
            dist_exit = ((self.player.x - self.exit_pos[0]) ** 2 + (self.player.y - self.exit_pos[1]) ** 2) ** 0.5
            if dist_exit < 0.5:
                if self.floor < FLOOR_COUNT:
                    self.state = "next"
                    pyxel.play(0, 4)
                else:
                    self.state = "clear"
                    pyxel.play(0, 4)

    def _update_heartbeat(self):
        """接近演出（音）: Entityが近いほど心拍が速くなる（ドクン・ドクンの2拍）"""
        if self.floor_frames <= 180:
            return
        dist = self.entity.distance_to(self.player)
        if dist >= 6.0:
            self._hb_timer = 0
            self._hb_second = 0
            return
        if dist < 1.5:
            interval = 40
        elif dist < 2.5:
            interval = 52
        elif dist < 4.0:
            interval = 68
        else:
            interval = 88
        if self._hb_second > 0:
            self._hb_second -= 1
            if self._hb_second == 0:
                pyxel.play(0, 3)
        self._hb_timer -= 1
        if self._hb_timer <= 0:
            pyxel.play(0, 3)
            self._hb_second = 9
            self._hb_timer = interval

    # ---------- draw ----------
    def draw(self):
        pyxel.cls(0)

        if self.state == "title":
            self._draw_title()
            return

        if self.state == "clear":
            self._draw_center_panel("ESCAPED!", 8)
            return
        if self.state == "over":
            self._draw_center_panel(self.over_reason, 14)
            return
        if self.state == "next":
            self._draw_next_panel()
            return

        self.camera.render(
            self.player, self.map, self.items, self.entity,
            exit_open=self.player.keys >= 2,
            exit_pos=self.exit_pos,
            shade_bonus=1 if self.floor >= 3 else 0,
        )
        self._draw_hud()
        self._draw_proximity_fx()
        self.touch.draw()

    def _draw_next_panel(self):
        pyxel.rect(0, 0, SCREEN_W, SCREEN_H, 0)
        px, pw, ph = 40, SCREEN_W - 80, 58
        py = SCREEN_H // 2 - ph // 2
        pyxel.rect(px, py, pw, ph, 1)
        pyxel.rectb(px, py, pw, ph, 8)
        pyxel.rectb(px + 1, py + 1, pw - 2, ph - 2, 8)
        self._text_center(py + 10, f"FLOOR {self.floor} CLEAR!", 8, bold=True)
        self._text_center(py + 28, f"NEXT: FLOOR {self.floor + 1} - IT IS FASTER", 14)
        if (pyxel.frame_count // 30) % 2 == 0:
            self._text_center(py + 42, "TAP / ENTER: NEXT FLOOR", 11)

    def _draw_proximity_fx(self):
        """接近演出（画面）: 近いほど画面の縁が赤く脈打ち、ノイズが増える"""
        if self.floor_frames <= 180:
            return
        dist = self.entity.distance_to(self.player)
        if dist >= 5.0:
            return
        intensity = (5.0 - dist) / 5.0  # 0.0〜1.0
        pulse = 0.6 + 0.4 * pyxel.sin((pyxel.frame_count * 12) % 360)
        thickness = max(1, int(1 + intensity * 9 * pulse))
        for t in range(thickness):
            col = 14 if t % 2 == 0 else 13
            pyxel.rectb(t, t, SCREEN_W - t * 2, SCREEN_H - t * 2, col)
        # 静電気ノイズ
        n = int(intensity * 46)
        for _ in range(n):
            pyxel.pset(pyxel.rndi(0, SCREEN_W - 1), pyxel.rndi(0, SCREEN_H - 1), 15)
        if dist < 2.5:
            pyxel.text(SCREEN_W // 2 - 20, 6, "!! RUN !!", 14)

    def _draw_title(self):
        cy = SCREEN_H // 2
        pyxel.rect(0, 0, SCREEN_W, SCREEN_H, 7)
        pyxel.rect(0, cy - 40, SCREEN_W, 52, 5)
        self._text_center(cy - 30, "THE BACKROOMS", 0, bold=True)
        self._text_center(cy - 16, "- ESCAPE -", 0)
        self._text_center(cy + 28, "FIND 2 KEYS, ESCAPE ALL 3 FLOORS", 12)
        self._text_center(cy + 42, "DON'T LET IT CATCH YOU", 12)
        self._text_center(cy + 58, "PAD: L-STICK MOVE / R-STICK TURN / A JUMP", 10)
        self._text_center(cy + 70, "TOUCH: STICK = MOVE + TURN", 10)
        if (pyxel.frame_count // 30) % 2 == 0:
            self._text_center(cy + 86, "PRESS ENTER / TAP TO START", 11)

    def _draw_hud(self):
        # 走査線（ベタ描き、網々にならないようディザは使わない）
        scan_y = (pyxel.frame_count * 2) % SCREEN_H
        pyxel.line(0, scan_y, SCREEN_W, scan_y, 9)

        sec = self.play_frames // 60
        pyxel.text(6, 6, f"REC 00:{sec // 60:02}:{sec % 60:02}", 12)
        pyxel.text(6, 16, f"BATTERY: {int(self.player.battery)}%", 11 if self.player.battery > 20 else 14)
        pyxel.text(6, 26, f"KEYS: {self.player.keys} / 2", 8)
        pyxel.text(6, 36, f"FLOOR: {self.floor} / {FLOOR_COUNT}", 10)
        if self.player.keys >= 2:
            pyxel.text(6, 46, "GO TO THE EXIT!", 11)
        if not self.touch.enabled:
            pyxel.text(6, SCREEN_H - 20, "PAD: L-STICK MOVE R-STICK TURN A:JUMP LB/RB:RUN B:CROUCH", 10)
            pyxel.text(6, SCREEN_H - 10, "WASD:MOVE ARROWS:TURN SHIFT:RUN C:CROUCH SPACE:JUMP", 11)

    @staticmethod
    def _text_center(y, text, col, bold=False):
        x = SCREEN_W // 2 - len(text) * 2
        # 影をつけて読みやすくする
        pyxel.text(x + 1, y + 1, text, 0)
        pyxel.text(x, y, text, col)
        if bold:
            pyxel.text(x + 1, y, text, col)

    def _draw_center_panel(self, message, col):
        # 背景はベタ塗りの黒にして、文字を確実に読めるようにする
        pyxel.rect(0, 0, SCREEN_W, SCREEN_H, 0)
        # パネルの枠
        px, pw, ph = 40, SCREEN_W - 80, 58
        py = SCREEN_H // 2 - ph // 2
        pyxel.rect(px, py, pw, ph, 1)
        pyxel.rectb(px, py, pw, ph, col)
        pyxel.rectb(px + 1, py + 1, pw - 2, ph - 2, col)

        self._text_center(py + 10, message, col, bold=True)
        sec = self.play_frames // 60
        self._text_center(py + 28, f"TIME  {sec // 60:02}:{sec % 60:02}", 12)
        if (pyxel.frame_count // 30) % 2 == 0:
            self._text_center(py + 42, "PRESS R / TAP TO RESTART", 11)


if __name__ == "__main__":
    App()
