import math

from clashroyalebuildabot import Cards
from clashroyalebuildabot.actions.generic.action import Action
from clashroyalebuildabot.policy.card_roles import get_card_role


class KnightAction(Action):
    CARD = Cards.KNIGHT

    def calculate_score(self, state):
        lane = "left" if self.tile_x <= 8 else "right"
        best = [0]
        left_open = state.numbers.left_enemy_princess_hp.number <= 0
        right_open = state.numbers.right_enemy_princess_hp.number <= 0
        open_lane = left_open if lane == "left" else right_open

        # Knight should be able to defend and also become the frontline of a push.
        if self.tile_y < 8 or self.tile_y > (22 if open_lane else 17):
            return [0]

        support_y = None
        for ally in state.allies:
            ally_lane = "left" if ally.position.tile_x <= 8 else "right"
            ally_role = get_card_role(ally.unit.name)
            if ally_lane == lane and ally_role.is_backline_support:
                support_y = (
                    ally.position.tile_y
                    if support_y is None
                    else max(support_y, ally.position.tile_y)
                )

        if support_y is not None:
            if open_lane and support_y >= 17 and 15 <= self.tile_y <= 22:
                gap = self.tile_y - support_y
                if 0 <= gap <= 3:
                    return [1.15, -abs(gap - 1)]
                if -2 <= gap <= 4:
                    return [0.95, -abs(gap - 1)]
            if 12 <= self.tile_y <= 17:
                distance_y = support_y - self.tile_y
                if -1 <= distance_y <= 3:
                    return [0.9, distance_y]

        for det in state.enemies:
            enemy_lane = "left" if det.position.tile_x <= 8 else "right"
            role = get_card_role(det.unit.name)
            if enemy_lane != lane:
                continue
            if det.position.tile_y > 16:
                continue

            distance = math.hypot(
                det.position.tile_x - self.tile_x,
                det.position.tile_y - self.tile_y,
            )
            base = 0.55
            if role.is_frontline or role.is_tank or role.is_mini_tank or role.is_wincon:
                base += 0.3
            if 10 <= self.tile_y <= 15:
                base += 0.15
            candidate = [base, -distance]
            if candidate > best:
                best = candidate

        return best
