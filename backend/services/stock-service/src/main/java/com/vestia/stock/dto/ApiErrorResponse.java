package com.vestia.stock.dto;

import java.time.Instant;
import java.util.Map;

public record ApiErrorResponse(
        Instant timestamp,
        int status,
        String title,
        String message,
        String path,
        Map<String, String> fields) {}
