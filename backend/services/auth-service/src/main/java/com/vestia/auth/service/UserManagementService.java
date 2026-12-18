package com.vestia.auth.service;

import com.vestia.auth.dto.CreateUserRequest;
import com.vestia.auth.dto.RegisterRequest;
import com.vestia.auth.dto.UserResponse;
import com.vestia.auth.entity.RoleEntity;
import com.vestia.auth.entity.UserEntity;
import com.vestia.auth.repository.RoleRepository;
import com.vestia.auth.repository.UserRepository;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Service
public class UserManagementService {

    private final UserRepository userRepository;
    private final RoleRepository roleRepository;
    private final PasswordEncoder passwordEncoder;

    public UserManagementService(
            UserRepository userRepository,
            RoleRepository roleRepository,
            PasswordEncoder passwordEncoder) {
        this.userRepository = userRepository;
        this.roleRepository = roleRepository;
        this.passwordEncoder = passwordEncoder;
    }

    @Transactional(readOnly = true)
    public List<String> getRoleNames() {
        return roleRepository.findAll().stream()
                .map(RoleEntity::getName)
                .sorted(String.CASE_INSENSITIVE_ORDER)
                .toList();
    }

    @Transactional
    public UserResponse createUser(CreateUserRequest request) {
        String email = normalizeEmail(request.email());
        ensureEmailAvailable(email);

        Set<String> roleNames = request.roles().stream()
                .map(role -> role.strip().toUpperCase(Locale.ROOT))
                .collect(LinkedHashSet::new, Set::add, Set::addAll);
        return saveUser(email, request.password(), findRoles(roleNames));
    }

    @Transactional
    public UserResponse registerCustomer(RegisterRequest request) {
        String email = normalizeEmail(request.email());
        ensureEmailAvailable(email);
        RoleEntity customerRole = findRole("CUSTOMER");
        return saveUser(email, request.password(), Set.of(customerRole));
    }

    private Set<RoleEntity> findRoles(Set<String> roleNames) {
        Set<RoleEntity> roles = new LinkedHashSet<>();
        for (String roleName : roleNames) {
            roles.add(findRole(roleName));
        }
        return roles;
    }

    private RoleEntity findRole(String roleName) {
        List<RoleEntity> matches = roleRepository.findAllByNameIgnoreCase(roleName);
        if (matches.isEmpty()) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "Le rôle demandé n’existe pas: " + roleName);
        }
        if (matches.size() > 1) {
            throw new IllegalStateException("The auth.roles table contains duplicate " + roleName + " roles.");
        }
        return matches.getFirst();
    }

    private String normalizeEmail(String email) {
        return email.strip().toLowerCase(Locale.ROOT);
    }

    private void ensureEmailAvailable(String email) {
        if (userRepository.findByEmailIgnoreCase(email).isPresent()) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Un utilisateur avec cet email existe déjà.");
        }
    }

    private UserResponse saveUser(String email, String password, Set<RoleEntity> roles) {
        UserEntity user = new UserEntity(email, passwordEncoder.encode(password), roles);
        return toResponse(userRepository.save(user));
    }

    private UserResponse toResponse(UserEntity user) {
        List<String> roleNames = user.getRoles().stream()
                .map(RoleEntity::getName)
                .sorted(String.CASE_INSENSITIVE_ORDER)
                .toList();
        return new UserResponse(user.getId(), user.getEmail(), roleNames);
    }
}
