package com.vestia.auth.dto;

import java.util.List;

public record UserResponse(Integer id, String email, List<String> roles) {
}
