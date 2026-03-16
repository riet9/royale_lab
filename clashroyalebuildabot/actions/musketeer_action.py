import math

from clashroyalebuildabot import Cards
from clashroyalebuildabot.actions.generic.action import Action
from clashroyalebuildabot.policy.card_roles import get_card_role


class MusketeerAction(Action):
    CARD = Cards.MUSKETEER

    def calculate_score(self, state):
        best = [0]
        lane = "left" if self.tile_x <= 8 else "right"
        ally_frontline_ahead = False
        furthest_frontline_y = -1

        # Prefer classic backline/support placements rather than frontline commits.
        for ally in state.allies:
            ally_lane = "left" if ally.position.tile_x <= 8 else "right"
            ally_role = get_card_role(ally.unit.name)
            if ally_lane == lane and (
                ally_role.is_frontline
                or ally_role.is_tank
                or ally_role.is_mini_tank
                or ally_role.is_wincon
            ):
                ally_frontline_ahead = True
                furthest_frontline_y = max(furthest_frontline_y, ally.position.tile_y)

        max_y = 20 if ally_frontline_ahead and furthest_frontline_y >= 16 else 16
        if self.tile_y < 9 or self.tile_y > max_y:
            return [0]

        support_bonus = 0.0
        for ally in state.allies:
            ally_lane = "left" if ally.position.tile_x <= 8 else "right"
            ally_role = get_card_role(ally.unit.name)
            if ally_lane == lane and (
                ally_role.is_frontline
                or ally_role.is_tank
                or ally_role.is_mini_tank
                or ally_role.is_wincon
            ):
                if ally.position.tile_y >= self.tile_y:
                    support_bonus = 0.35
                    break
        if ally_frontline_ahead and 14 <= self.tile_y <= 19:
            support_bonus += 0.35
        if ally_frontline_ahead and self.tile_y > furthest_frontline_y:
            support_bonus -= 0.5

        for det in state.enemies:
            enemy_lane = "left" if det.position.tile_x <= 8 else "right"
            distance = math.hypot(
                det.position.tile_x - self.tile_x,
                det.position.tile_y - self.tile_y,
            )
            role = get_card_role(det.unit.name)

            if enemy_lane != lane and distance > 4.5:
                continue
            if distance < 3.5:
                continue

            base = 0.4
            if role.is_air_unit:
                base += 0.45
            if role.is_backline_support:
                base += 0.25
            if role.is_wincon:
                base += 0.2
            if 4.0 <= distance <= 7.0:
                base += 0.25
            base += support_bonus

            candidate = [base, -distance]
            if candidate > best:
                best = candidate

        return best
