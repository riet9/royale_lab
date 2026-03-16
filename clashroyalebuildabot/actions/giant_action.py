from clashroyalebuildabot import Cards
from clashroyalebuildabot.actions.generic.action import Action
from clashroyalebuildabot.policy.card_roles import get_card_role


class GiantAction(Action):
    CARD = Cards.GIANT

    def calculate_score(self, state):
        if state.numbers.elixir.number < self.CARD.cost:
            return [0]

        left_hp = state.numbers.left_enemy_princess_hp.number
        right_hp = state.numbers.right_enemy_princess_hp.number
        lane = "left" if self.tile_x <= 8 else "right"
        left_support = any(
            det.position.tile_x <= 8
            and get_card_role(det.unit.name).is_backline_support
            for det in state.allies
        )
        right_support = any(
            det.position.tile_x > 8
            and get_card_role(det.unit.name).is_backline_support
            for det in state.allies
        )
        left_support_y = max(
            (
                det.position.tile_y
                for det in state.allies
                if det.position.tile_x <= 8
                and get_card_role(det.unit.name).is_backline_support
            ),
            default=None,
        )
        right_support_y = max(
            (
                det.position.tile_y
                for det in state.allies
                if det.position.tile_x > 8
                and get_card_role(det.unit.name).is_backline_support
            ),
            default=None,
        )
        open_left = left_hp <= 0
        open_right = right_hp <= 0

        if lane == "left":
            if not (2 <= self.tile_x <= 6):
                return [0]
            min_y, max_y = (13, 22) if open_left else (13, 17)
            if not (min_y <= self.tile_y <= max_y):
                return [0]
            base = 0.7 if left_support else 0.52
            if state.numbers.elixir.number >= 8:
                base += 0.18
            if 14 <= self.tile_y <= 17:
                base += 0.15
            if open_left and 18 <= self.tile_y <= 22:
                base += 0.3
            if open_left and left_support_y is not None and left_support_y >= 17:
                gap = self.tile_y - left_support_y
                if 0 <= gap <= 3:
                    base += 0.55
                elif -2 <= gap <= 4:
                    base += 0.25
            return [base, left_hp > 0, left_hp <= right_hp]

        if not (10 <= self.tile_x <= 14):
            return [0]
        min_y, max_y = (13, 22) if open_right else (13, 17)
        if not (min_y <= self.tile_y <= max_y):
            return [0]
        base = 0.7 if right_support else 0.52
        if state.numbers.elixir.number >= 8:
            base += 0.18
        if 14 <= self.tile_y <= 17:
            base += 0.15
        if open_right and 18 <= self.tile_y <= 22:
            base += 0.3
        if open_right and right_support_y is not None and right_support_y >= 17:
            gap = self.tile_y - right_support_y
            if 0 <= gap <= 3:
                base += 0.55
            elif -2 <= gap <= 4:
                base += 0.25
        return [base, right_hp > 0, right_hp <= left_hp]
