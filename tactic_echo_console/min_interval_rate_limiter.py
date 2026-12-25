"""实验项目专用输入限流器：最小间隔语义（全局/滚轮各 >= 100ms）。

正式版 tek/src/dispatch_rate_limiter.py 使用 1 秒滑窗计数（全局 10 次/秒、
滚轮 5 次/秒），允许短时突发。本实验按用户要求改为“任意两次派发之间至少
间隔 100ms”，因此接口与正式版保持一致，但放行判断从滑窗计数改为时间戳间隔。

不改变正式版任何文件；仅由实验 InputProtection 引用。
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from time import monotonic
from typing import Callable


@dataclass(frozen=True)
class RateReservation:
    reservation_id: int
    timestamp: float
    is_wheel: bool


@dataclass
class MinIntervalRateLimiter:
    min_interval_ms: int = 100
    wheel_min_interval_ms: int = 100
    clock: Callable[[], float] = monotonic
    _all: deque[RateReservation] = field(default_factory=deque)
    _wheel: deque[RateReservation] = field(default_factory=deque)
    _next_reservation_id: int = 1
    _last_allow_reservation: RateReservation | None = None

    def __post_init__(self) -> None:
        self.min_interval_ms = max(1, int(self.min_interval_ms))
        self.wheel_min_interval_ms = max(1, int(self.wheel_min_interval_ms))

    @staticmethod
    def _is_wheel(plan) -> bool:
        return any(getattr(event, 'event', None) == 'wheel'
                   for event in getattr(plan, 'events', ()))

    @staticmethod
    def _last_time(events: deque[RateReservation]):
        return events[-1].timestamp if events else None

    def reserve(self, plan):
        """在派发前预留额度；距上一次成功预留不足最小间隔时拒绝。"""
        now = float(self.clock())
        # 极小容差抵消浮点表示误差；真实派发精度远高于该量级。
        epsilon = 1e-9
        last_global = self._last_time(self._all)
        if last_global is not None and now - last_global + epsilon < self.min_interval_ms / 1000.0:
            return None, f"dispatch_rate_limited:global:min_interval_{self.min_interval_ms}ms"
        is_wheel = self._is_wheel(plan)
        last_wheel = self._last_time(self._wheel)
        if is_wheel and last_wheel is not None and now - last_wheel + epsilon < self.wheel_min_interval_ms / 1000.0:
            return None, f"dispatch_rate_limited:wheel:min_interval_{self.wheel_min_interval_ms}ms"
        reservation = RateReservation(self._next_reservation_id, now, is_wheel)
        self._next_reservation_id += 1
        self._all.append(reservation)
        if is_wheel:
            self._wheel.append(reservation)
        return reservation, 'dispatch_rate_ok'

    def allow(self, plan):
        reservation, reason = self.reserve(plan)
        self._last_allow_reservation = reservation
        return reservation is not None, reason

    def claim_last_allow_reservation(self):
        reservation = self._last_allow_reservation
        self._last_allow_reservation = None
        return reservation

    @staticmethod
    def _remove_identity(events: deque[RateReservation], reservation: RateReservation) -> bool:
        for index, item in enumerate(events):
            if item is reservation:
                del events[index]
                return True
        return False

    def rollback(self, reservation) -> bool:
        """后续安全门拒绝时归还额度；被归还的预留不再计入间隔。"""
        if reservation is None:
            return False
        removed = self._remove_identity(self._all, reservation)
        if reservation.is_wheel:
            self._remove_identity(self._wheel, reservation)
        return removed

    def commit(self, reservation) -> bool:
        if reservation is None:
            return False
        return any(item is reservation for item in self._all)

    def reset(self) -> None:
        self._all.clear()
        self._wheel.clear()
        self._last_allow_reservation = None

    def snapshot(self) -> dict:
        now = float(self.clock())
        return {
            'semantics': 'min_interval',
            'min_interval_ms': self.min_interval_ms,
            'wheel_min_interval_ms': self.wheel_min_interval_ms,
            'max_per_second': int(1000 / self.min_interval_ms),
            'max_wheel_per_second': int(1000 / self.wheel_min_interval_ms),
            'used_global': sum(1 for r in self._all if r.timestamp > now - 1.0),
            'used_wheel': sum(1 for r in self._wheel if r.timestamp > now - 1.0),
            'last_global_at': self._last_time(self._all),
            'last_wheel_at': self._last_time(self._wheel),
        }
