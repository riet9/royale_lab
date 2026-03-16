from clashroyalebuildabot import Cards
from clashroyalebuildabot.actions.generic.action import Action
from clashroyalebuildabot.policy.card_roles import get_card_role


class ArchersAction(Action):
    CARD = Cards.ARCHERS

    def calculate_score(self, state):
        score = [0]
        lane = "left" if self.tile_x <= 8 else "right"
        ally_frontline_ahead = False
        furthest_frontline_y = -1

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
                    support_bonus = 0.25
                    break
        if ally_frontline_ahead and 14 <= self.tile_y <= 19:
            support_bonus += 0.3
        if ally_frontline_ahead and self.tile_y > furthest_frontline_y:
            support_bonus -= 0.45

        for det in state.enemies:
            enemy_lane = "left" if det.position.tile_x <= 8 else "right"
            role = get_card_role(det.unit.name)
            if enemy_lane != lane:
                continue
            if det.position.tile_y > 16:
                continue

            base = 0.45
            if role.is_air_unit:
                base += 0.35
            if role.is_backline_support:
                base += 0.2
            if role.is_wincon:
                base += 0.15
            if 10 <= self.tile_y <= 15:
                base += 0.1
            base += support_bonus
            score = max(score, [base, self.tile_y - det.position.tile_y])
        return score
