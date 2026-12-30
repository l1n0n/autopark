def overlaps(a_start, a_end, b_start, b_end):
    """Пересекаются ли интервалы. Конец None — интервал открыт вправо."""
    a_ends_before_b = a_end is not None and a_end <= b_start
    b_ends_before_a = b_end is not None and b_end <= a_start
    return not (a_ends_before_b or b_ends_before_a)


def odometer_gap(prev_end, start):
    """Назад — всегда нарушение, вперёд — только больше 5 км."""
    return start < prev_end or start - prev_end > 5