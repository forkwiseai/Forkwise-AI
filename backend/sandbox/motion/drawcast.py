"""Forkwise Draw cast: rigged flat-vector characters, a pose library and props.

    hero = k.character(skin="#F2B27E", hair="#3A2A1E", shirt="#3E7BD9", pants="#2B3150", hat="helmet")
    hero.draw(c, x, floor_y, k.pose.walk(t), size=520, mouth=k.mouth(t), t=t)

A pose is a plain dict, so poses can be mixed: k.pose.blend(k.pose.idle(t), k.pose.wave(t), 0.7).
Angles are radians measured from hanging straight down; positive swings toward the way the character faces."""
import math

import cairo

from drawbase import TAU, clamp, eo, eio, eob, lerp, hexcolor, hash01, keys, mixc

SKINS = ["#F6D3B3", "#F2B27E", "#D9985F", "#B9774A", "#8A5A3B", "#5E3B28"]
HAIRS = ["#1E1A18", "#3A2A1E", "#6B4A2B", "#B98A4B", "#D8B56A", "#8A8F96", "#C2452D"]

NEUTRAL = {"lean": 0.0, "bob": 0.0, "head": 0.0, "look": 0.0, "brow": 0.0, "smile": 0.25,
           "armL": 0.08, "elL": 0.1, "armR": 0.08, "elR": 0.1, "legL": 0.0, "knL": 0.0, "legR": 0.0, "knR": 0.0}


class Pose:
    """The pose library. Every method takes the time t in seconds and returns a pose dict."""

    def make(self, **values):
        pose = dict(NEUTRAL)
        pose.update(values)
        return pose

    def blend(self, a, b, amount):
        amount = clamp(amount)
        return {key: lerp(a.get(key, NEUTRAL[key]), b.get(key, NEUTRAL[key]), amount) for key in NEUTRAL}

    def idle(self, t, speed=1.0):
        s = math.sin(t * 1.8 * speed)
        return self.make(bob=0.004 * s, armL=0.08 + 0.03 * s, armR=0.08 - 0.03 * s, head=0.02 * math.sin(t * 0.9 * speed))

    def walk(self, t, speed=1.7):
        ph = t * speed * TAU
        s, c2 = math.sin(ph), math.cos(ph)
        return self.make(lean=0.06, bob=0.014 * abs(c2), head=0.0,
                         legL=0.55 * s, knL=max(0.0, -s) * 0.9 + 0.05, legR=-0.55 * s, knR=max(0.0, s) * 0.9 + 0.05,
                         armL=-0.5 * s, elL=0.25 + 0.2 * max(0, -s), armR=0.5 * s, elR=0.25 + 0.2 * max(0, s), smile=0.3)

    def run(self, t, speed=2.8):
        ph = t * speed * TAU
        s, c2 = math.sin(ph), math.cos(ph)
        return self.make(lean=0.2, bob=0.03 * abs(c2),
                         legL=0.9 * s, knL=max(0.0, -s) * 1.5 + 0.1, legR=-0.9 * s, knR=max(0.0, s) * 1.5 + 0.1,
                         armL=-0.9 * s, elL=1.2, armR=0.9 * s, elR=1.2, smile=0.1)

    def wave(self, t):
        s = math.sin(t * 7)
        return self.make(armR=2.7, elR=0.5 + 0.5 * s, armL=0.1, smile=0.7, head=0.05)

    def cheer(self, t, speed=3.0):
        s = math.sin(t * speed * TAU)
        jump = max(0.0, s)
        return self.make(bob=0.07 * jump, armL=2.9 + 0.2 * s, elL=0.2, armR=2.9 - 0.2 * s, elR=0.2,
                         legL=0.15 * jump, knL=0.4 * jump, legR=-0.15 * jump, knR=0.4 * jump, smile=1.0, brow=0.4)

    def point(self, t, direction=1.45):
        return self.make(armR=direction, elR=0.05, armL=0.1, lean=0.04, smile=0.2)

    def think(self, t):
        return self.make(armR=1.9, elR=2.3, armL=0.3, elL=0.3, head=0.1, brow=-0.3, smile=0.0, look=-0.6)

    def shrug(self, t):
        up = 0.5 + 0.5 * math.sin(t * 3)
        return self.make(armL=0.9 + 0.2 * up, elL=1.3, armR=0.9 + 0.2 * up, elR=1.3, head=0.06 * up, brow=0.5, smile=-0.2)

    def sad(self, t):
        return self.make(lean=0.12, head=0.22, armL=0.02, armR=0.02, smile=-0.8, brow=-0.6, look=0.0, bob=-0.004)

    def scared(self, t):
        s = math.sin(t * 28)
        return self.make(armL=1.1 + 0.02 * s, elL=1.6, armR=1.1 - 0.02 * s, elR=1.6, lean=-0.08, smile=-0.9, brow=0.9, bob=0.002 * s)

    def type(self, t):
        """Sitting hands forward, fingers moving: laptop work."""
        s = math.sin(t * 14)
        return self.make(lean=0.18, head=0.12, armL=1.2 + 0.08 * s, elL=1.5 - 0.1 * s, armR=1.2 - 0.08 * s, elR=1.5 + 0.1 * s,
                         legL=1.35, knL=1.2, legR=1.35, knR=1.2, smile=-0.3, brow=-0.5, bob=-0.14)

    def sit(self, t):
        return self.make(armL=0.6, elL=1.0, armR=0.6, elR=1.0, legL=1.35, knL=1.2, legR=1.35, knR=1.2, bob=-0.14, smile=0.2)

    def carry(self, t):
        return self.make(armL=1.15, elL=1.0, armR=1.15, elR=1.0, lean=-0.03)

    def salute(self, t):
        return self.make(armR=2.3, elR=2.5, armL=0.08, smile=0.1, brow=-0.1)

    def pull(self, t, speed=1.4):
        """Hauling a rope hand over hand, as when raising a flag."""
        ph = t * speed * TAU
        s = math.sin(ph)
        return self.make(armL=2.4 - 0.9 * max(0, s), elL=0.15, armR=2.4 - 0.9 * max(0, -s), elR=0.15, lean=-0.04 + 0.03 * s,
                         legL=-0.12, legR=0.12, bob=0.012 * abs(s), smile=0.0, brow=-0.2)

    def hammer(self, t, speed=1.5):
        s = (math.sin(t * speed * TAU) + 1) / 2
        return self.make(armR=lerp(2.6, 0.5, s ** 2), elR=lerp(0.4, 0.9, s ** 2), armL=0.9, elL=1.0, lean=lerp(-0.05, 0.14, s ** 2))

    def lookup(self, t):
        return self.make(head=-0.25, look=0.8, brow=0.4, smile=0.4)


class Character:
    def __init__(self, skin=None, hair=None, shirt="#4C7BD9", pants="#2B3150", shoes="#1E1E26", hat=None, hat_col="#F4F4F0", hair_style="short", face="smile", seed=0):
        self.skin = hexcolor(skin or SKINS[int(hash01(seed, 1) * len(SKINS))])
        self.hair = hexcolor(hair or HAIRS[int(hash01(seed, 2) * len(HAIRS))])
        self.shirt, self.pants, self.shoes = hexcolor(shirt), hexcolor(pants), hexcolor(shoes)
        self.hat, self.hat_col = hat, hexcolor(hat_col)
        self.hair_style = hair_style
        self.face = face

    @staticmethod
    def _dark(col, k=0.72):
        return tuple(v * k for v in col)

    def joints(self, x, y, pose, size, flip=False):
        """World positions of the body points, so props can be glued to the hands: hand_l, hand_r, head, hip, foot_l, foot_r."""
        s = size
        f = -1 if flip else 1
        leg, torso = 0.40 * s, 0.30 * s
        bob = pose["bob"] * s
        hip = (x, y - leg + bob * -1)
        lean = pose["lean"]
        shoulder_c = (hip[0] + math.sin(lean) * torso * f, hip[1] - math.cos(lean) * torso)
        out = {"hip": hip, "shoulder": shoulder_c}
        head_r = 0.115 * s
        out["head"] = (shoulder_c[0] + math.sin(lean + pose["head"]) * head_r * 1.35 * f, shoulder_c[1] - math.cos(lean + pose["head"]) * head_r * 1.55)
        for side, key_up, key_el, sx in (("l", "armL", "elL", -1), ("r", "armR", "elR", 1)):
            sh = (shoulder_c[0] + sx * 0.112 * s * math.cos(lean), shoulder_c[1] + 0.035 * s + sx * 0.112 * s * math.sin(lean) * 0.5)
            a1 = pose[key_up] * f
            e1 = (sh[0] + 0.15 * s * math.sin(a1), sh[1] + 0.15 * s * math.cos(a1))
            a2 = a1 + pose[key_el] * f
            out["hand_" + side] = (e1[0] + 0.15 * s * math.sin(a2), e1[1] + 0.15 * s * math.cos(a2))
            out["elbow_" + side] = e1
            out["shoulder_" + side] = sh
        for side, key_up, key_kn, sx in (("l", "legL", "knL", -0.045), ("r", "legR", "knR", 0.045)):
            hp = (hip[0] + sx * s, hip[1])
            a1 = pose[key_up] * f
            k1 = (hp[0] + 0.2 * s * math.sin(a1), hp[1] + 0.2 * s * math.cos(a1))
            a2 = a1 - pose[key_kn] * f
            out["foot_" + side] = (k1[0] + 0.2 * s * math.sin(a2), k1[1] + 0.2 * s * math.cos(a2))
            out["knee_" + side] = k1
            out["hip_" + side] = hp
        return out

    def _limb(self, c, p0, p1, p2, width, col, outline=None):
        c.save()
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        c.move_to(*p0)
        c.line_to(*p1)
        c.line_to(*p2)
        if outline:
            c.set_source_rgba(*outline, 1)
            c.set_line_width(width + 5)
            c.stroke_preserve()
        c.set_source_rgba(col[0], col[1], col[2], 1)
        c.set_line_width(width)
        c.stroke()
        c.restore()

    def draw(self, c, x, y, pose=None, size=520, mouth=0.0, t=0.0, flip=False, a=1.0, shadow=True, blink=None):
        """Draw the character with feet at (x, y). size = full height in px. mouth 0..1 opens the mouth (see k.mouth). Returns the joints."""
        pose = pose or NEUTRAL
        pose = {**NEUTRAL, **pose}
        s = size
        f = -1 if flip else 1
        j = self.joints(x, y, pose, size, flip)
        outline = self._dark(self.shirt, 0.5)
        c.push_group()
        if shadow:
            c.save()
            c.translate(x, y + 4)
            c.scale(1, 0.12)
            g = cairo.RadialGradient(0, 0, 0, 0, 0, 0.22 * s)
            g.add_color_stop_rgba(0, 0, 0, 0, 0.35)
            g.add_color_stop_rgba(1, 0, 0, 0, 0)
            c.set_source(g)
            c.arc(0, 0, 0.22 * s, 0, TAU)
            c.fill()
            c.restore()
        # far arm and far leg first
        arm_w, leg_w = 0.072 * s, 0.088 * s
        skin_d = self._dark(self.skin, 0.88)
        pants_d = self._dark(self.pants, 0.8)
        self._limb(c, j["shoulder_l"], j["elbow_l"], j["hand_l"], arm_w, self._dark(self.shirt, 0.82))
        self._hand(c, j["hand_l"], s, skin_d)
        self._limb(c, j["hip_l"], j["knee_l"], j["foot_l"], leg_w, pants_d)
        self._shoe(c, j["foot_l"], s, f, self._dark(self.shoes, 0.85))
        # torso
        c.save()
        hip, sh = j["hip"], j["shoulder"]
        c.translate(*hip)
        c.rotate(pose["lean"] * f)
        tw, th = 0.25 * s, 0.31 * s
        self.rr(c, -tw / 2, -th, tw, th + 0.03 * s, 0.07 * s)
        c.set_source_rgba(*self.shirt, 1)
        c.fill_preserve()
        c.set_source_rgba(*outline, 0.0)
        c.new_path()
        self.rr(c, -tw / 2, -0.07 * s, tw, 0.1 * s, 0.04 * s)
        c.set_source_rgba(*self.pants, 1)
        c.fill()
        # collar / stripe detail
        c.set_source_rgba(*self._dark(self.shirt, 0.88), 1)
        c.rectangle(-tw / 2, -th * 0.55, tw, 0.018 * s)
        c.fill()
        c.restore()
        # near leg, head, near arm
        self._limb(c, j["hip_r"], j["knee_r"], j["foot_r"], leg_w, self.pants)
        self._shoe(c, j["foot_r"], s, f, self.shoes)
        self._head(c, j["head"], s, pose, mouth, t, f, blink)
        self._limb(c, j["shoulder_r"], j["elbow_r"], j["hand_r"], arm_w, self.shirt)
        self._hand(c, j["hand_r"], s, self.skin)
        c.pop_group_to_source()
        c.paint_with_alpha(a)
        return j

    @staticmethod
    def rr(c, x, y, w, h, r):
        r = min(r, w / 2, h / 2)
        c.new_sub_path()
        c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
        c.close_path()

    def _hand(self, c, p, s, col):
        c.set_source_rgba(*col, 1)
        c.arc(p[0], p[1], 0.044 * s, 0, TAU)
        c.fill()

    def _shoe(self, c, p, s, f, col):
        c.save()
        c.translate(p[0] + 0.03 * s * f, p[1] + 0.012 * s)
        c.scale(1, 0.55)
        c.set_source_rgba(*col, 1)
        c.arc(0, 0, 0.07 * s, 0, TAU)
        c.fill()
        c.restore()

    def _head(self, c, p, s, pose, mouth, t, f, blink):
        r = 0.115 * s
        c.save()
        c.translate(*p)
        c.rotate(pose["head"] * f)
        # neck
        c.set_source_rgba(*self._dark(self.skin, 0.9), 1)
        c.rectangle(-0.03 * s, r * 0.7, 0.06 * s, 0.07 * s)
        c.fill()
        # ears
        c.set_source_rgba(*self._dark(self.skin, 0.92), 1)
        for sx in (-1, 1):
            c.arc(sx * r * 0.98, 0.05 * r, r * 0.2, 0, TAU)
            c.fill()
        # head
        c.set_source_rgba(*self.skin, 1)
        c.arc(0, 0, r, 0, TAU)
        c.fill()
        # hair
        c.set_source_rgba(*self.hair, 1)
        if self.hair_style == "long":
            c.arc(0, -0.05 * r, r * 1.04, math.pi * 0.95, TAU * 1.03)
            c.line_to(r * 1.0, r * 0.9)
            c.line_to(r * 0.7, r * 0.6)
            c.line_to(-r * 0.7, r * 0.6)
            c.line_to(-r * 1.0, r * 0.9)
            c.close_path()
            c.fill()
        elif self.hair_style != "bald":
            c.arc(0, -0.08 * r, r * 1.04, math.pi * 1.02, TAU * 0.995)
            c.curve_to(r * 0.7, -r * 0.45, -r * 0.5, -r * 0.35, -r * 1.0, -r * 0.1)
            c.close_path()
            c.fill()
        # hat
        if self.hat == "helmet":
            c.set_source_rgba(*self.hat_col, 1)
            c.arc(0, -0.1 * r, r * 1.1, math.pi, TAU)
            c.close_path()
            c.fill()
            c.set_source_rgba(1, 0.55, 0.15, 1)
            c.rectangle(-r * 0.12, -r * 1.2, r * 0.24, r * 1.1)
            c.fill()
            c.set_source_rgba(*self.hat_col, 1)
            c.rectangle(-r * 1.2, -r * 0.14, r * 2.4, r * 0.18)
            c.fill()
        elif self.hat == "cap":
            c.set_source_rgba(*self.hat_col, 1)
            c.arc(0, -0.05 * r, r * 1.06, math.pi, TAU)
            c.close_path()
            c.fill()
            c.rectangle(0, -r * 0.18, r * 1.5 * (1 if f > 0 else -1), r * 0.16)
            c.fill()
        # face
        look = pose["look"] * r * 0.18
        c.set_source_rgba(0.12, 0.1, 0.12, 1)
        blinking = blink if blink is not None else (1.0 if (t % 3.4) > 3.28 else 0.0)
        for sx in (-1, 1):
            c.save()
            c.translate(sx * r * 0.38 + look, r * 0.0)
            c.scale(1, max(0.1, 1 - blinking * 0.9))
            c.arc(0, 0, r * 0.1, 0, TAU)
            c.fill()
            c.restore()
            c.set_line_width(r * 0.07)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            by = -r * 0.3 - pose["brow"] * r * 0.12
            tilt = pose["brow"] * r * 0.1
            c.move_to(sx * r * 0.38 - r * 0.16 + look, by + (tilt * sx))
            c.line_to(sx * r * 0.38 + r * 0.16 + look, by - (tilt * sx))
            c.stroke()
        # mouth
        my = r * 0.5
        if mouth > 0.08:
            c.save()
            c.translate(look * 0.5, my)
            c.scale(1, 1)
            c.set_source_rgba(0.35, 0.08, 0.1, 1)
            c.save()
            c.scale(1, 0.4 + 0.9 * mouth)
            c.arc(0, 0, r * 0.2 * (0.7 + 0.3 * mouth), 0, TAU)
            c.restore()
            c.fill()
            c.restore()
        else:
            c.set_line_width(r * 0.07)
            sm = pose["smile"]
            c.move_to(-r * 0.2 + look * 0.5, my)
            c.curve_to(-r * 0.1, my + r * 0.18 * sm, r * 0.1, my + r * 0.18 * sm, r * 0.2 + look * 0.5, my)
            c.stroke()
        c.restore()


class CastMixin:
    pose = Pose()

    def character(self, **kwargs):
        return Character(**kwargs)

    def walk_x(self, t, t0, t1, x0, x1, f=eio):
        """Position along a walk from x0 to x1 between t0 and t1 and whether the character is moving: (x, moving)."""
        p = clamp((t - t0) / (t1 - t0)) if t1 > t0 else 1.0
        return lerp(x0, x1, f(p)), 0 < p < 1

    def person_icon(self, c, x, y, s, col, skin=None, a=1.0, glow=None):
        """A small head-and-shoulders figure for crowds and grids; y is the baseline of the shoulders."""
        if glow:
            self.glow(c, x, y - s * 0.4, s * 1.1, glow, 0.35 * a)
        self.rgba(c, col, a)
        c.arc(x, y - s * 0.62, s * 0.26, 0, TAU)
        c.fill()
        c.move_to(x - s * 0.46, y)
        c.curve_to(x - s * 0.46, y - s * 0.42, x + s * 0.46, y - s * 0.42, x + s * 0.46, y)
        c.close_path()
        c.fill()

    def crowd(self, c, t, x, y, w, rows, cols, cell, col=None, lit=None, delay=0.0, stagger=0.04, a=1.0, lit_col=None):
        """A grid of people appearing one by one. lit = set of indexes shown in lit_col (for statistics such as '2 of 12')."""
        col = col or (0.35, 0.38, 0.6)
        lit_col = lit_col or self.ACC
        for r in range(rows):
            for q in range(cols):
                i = r * cols + q
                p = clamp((t - delay - i * stagger) / 0.4)
                if p <= 0:
                    continue
                px = x + (q + 0.5) * (w / cols)
                py = y + r * cell * 1.35
                self.person_icon(c, px, py - (1 - eo(p)) * 20, cell, lit_col if lit and i in lit else col, a=a * p)

    def flag_pole(self, c, x, y_base, height, progress=1.0, t=0.0, col=None, w=None, a=1.0, pole_col=None):
        """A flagpole with a flag that climbs it (progress 0..1) and ripples in the wind."""
        col = col or (0.9, 0.2, 0.25)
        w = w or height * 0.34
        pole_col = pole_col or (0.85, 0.85, 0.88)
        c.save()
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        self.rgba(c, pole_col, a)
        c.set_line_width(max(5, height * 0.018))
        c.move_to(x, y_base)
        c.line_to(x, y_base - height)
        c.stroke()
        self.rgba(c, (1, .85, .3), a)
        c.arc(x, y_base - height, max(6, height * 0.016), 0, TAU)
        c.fill()
        top = y_base - height * 0.1 - (height * 0.78) * eo(progress)
        fh = w * 0.62
        steps = 20
        self.rgba(c, col, a)
        c.move_to(x, top)
        for i in range(steps + 1):
            u = i / steps
            c.line_to(x + u * w, top + math.sin(u * 7 - t * 6) * w * 0.045 * u)
        for i in range(steps, -1, -1):
            u = i / steps
            c.line_to(x + u * w, top + fh + math.sin(u * 7 - t * 6) * w * 0.045 * u)
        c.close_path()
        c.fill()
        c.restore()
        return (x, top)

    def laptop(self, c, x, y, s, a=1.0, screen=None, t=0.0):
        """A laptop seen from the front. (x, y) is the middle of its base."""
        self.rgba(c, (0.55, 0.58, 0.65), a)
        self.rrect(c, x - s * 0.55, y - s * 0.04, s * 1.1, s * 0.06, s * 0.03)
        c.fill()
        self.rgba(c, (0.2, 0.22, 0.3), a)
        self.rrect(c, x - s * 0.46, y - s * 0.72, s * 0.92, s * 0.68, s * 0.04)
        c.fill()
        self.rgba(c, (0.18, 0.42, 0.85), a)
        self.rrect(c, x - s * 0.41, y - s * 0.67, s * 0.82, s * 0.58, s * 0.025)
        c.fill()
        for i in range(6):
            wdt = s * (0.18 + 0.4 * hash01(i, 91))
            on = clamp((t * 3 - i * 0.7) / 1.0) if screen != "static" else 1.0
            self.rgba(c, [(1, .7, .3), (.4, .9, .6), (1, 1, 1)][i % 3], 0.9 * a)
            c.rectangle(x - s * 0.36, y - s * 0.6 + i * s * 0.08, wdt * on, s * 0.03)
            c.fill()

    def desk(self, c, x, y, w, h=None, col=None, a=1.0):
        h = h or w * 0.07
        self.rgba(c, col or (0.28, 0.18, 0.12), a)
        c.rectangle(x - w / 2, y, w, h)
        c.fill()
        c.rectangle(x - w / 2 + w * 0.05, y + h, w * 0.05, h * 4)
        c.rectangle(x + w / 2 - w * 0.1, y + h, w * 0.05, h * 4)
        c.fill()

    def phone(self, c, x, y, w, h, a=1.0, col=None, screen=(0.97, 0.94, 0.9)):
        self.rgba(c, (0, 0, 0), 0.25 * a)
        self.rrect(c, x + 8, y + 12, w, h, w * 0.14)
        c.fill()
        self.rgba(c, col or (0.12, 0.12, 0.15), a)
        self.rrect(c, x, y, w, h, w * 0.14)
        c.fill()
        self.rgba(c, screen, a)
        self.rrect(c, x + w * 0.05, y + w * 0.12, w * 0.9, h - w * 0.2, w * 0.09)
        c.fill()

    def box(self, c, x, y, s, a=1.0, col=None):
        self.rgba(c, col or (0.78, 0.58, 0.36), a)
        c.rectangle(x - s / 2, y - s, s, s)
        c.fill()
        self.rgba(c, (0.6, 0.42, 0.24), a)
        c.rectangle(x - s * 0.06, y - s, s * 0.12, s)
        c.fill()

    def tree(self, c, x, y, s, t=0.0, a=1.0):
        self.rgba(c, (0.35, 0.22, 0.14), a)
        c.rectangle(x - s * 0.04, y - s * 0.4, s * 0.08, s * 0.4)
        c.fill()
        for dx, dy, r in ((0, -0.62, 0.3), (-0.18, -0.5, 0.22), (0.18, -0.5, 0.22)):
            self.rgba(c, (0.2, 0.55, 0.3), a)
            c.arc(x + dx * s + math.sin(t + dx) * 3, y + dy * s, r * s, 0, TAU)
            c.fill()

    def door_light(self, c, x, y, w, h, a=1.0, col=None):
        """A lit doorway, as in a visitor at the door scene."""
        col = col or (1, .86, .45)
        self.rgba(c, (0.25, 0.15, 0.1), a)
        c.rectangle(x - w / 2 - 12, y - h - 12, w + 24, h + 12)
        c.fill()
        g = cairo.LinearGradient(0, y - h, 0, y)
        g.add_color_stop_rgba(0, col[0], col[1], col[2], a)
        g.add_color_stop_rgba(1, col[0] * .9, col[1] * .8, col[2] * .6, a)
        c.set_source(g)
        c.rectangle(x - w / 2, y - h, w, h)
        c.fill()
