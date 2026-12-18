package com.vestia.auth.service;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

import com.vestia.auth.entity.RoleEntity;
import com.vestia.auth.entity.UserEntity;
import com.vestia.auth.repository.RoleRepository;
import com.vestia.auth.repository.UserRepository;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.springframework.boot.ApplicationArguments;
import org.springframework.security.crypto.password.PasswordEncoder;

class AdminAccountBootstrapTest {

    @Test
    void resetsPasswordForExistingAdminWhenExplicitlyEnabled() {
        RoleRepository roleRepository = mock(RoleRepository.class);
        UserRepository userRepository = mock(UserRepository.class);
        PasswordEncoder passwordEncoder = mock(PasswordEncoder.class);
        RoleEntity adminRole = mock(RoleEntity.class);
        UserEntity existingAdmin = new UserEntity(
                "admin@vestia.local",
                "old-hash",
                Set.of(adminRole));
        given(adminRole.getId()).willReturn(1);
        given(roleRepository.findAllByNameIgnoreCase("ADMIN")).willReturn(List.of(adminRole));
        given(userRepository.findByEmailIgnoreCase("admin@vestia.local"))
                .willReturn(Optional.of(existingAdmin));
        given(passwordEncoder.encode("new-password")).willReturn("new-hash");

        AdminAccountBootstrap bootstrap = new AdminAccountBootstrap(
                roleRepository,
                userRepository,
                passwordEncoder,
                "admin@vestia.local",
                "new-password",
                true);
        bootstrap.run(mock(ApplicationArguments.class));

        assertEquals("new-hash", existingAdmin.getPasswordHash());
        verify(userRepository).save(existingAdmin);
    }

    @Test
    void leavesExistingPasswordUntouchedWithoutExplicitResetFlag() {
        RoleRepository roleRepository = mock(RoleRepository.class);
        UserRepository userRepository = mock(UserRepository.class);
        PasswordEncoder passwordEncoder = mock(PasswordEncoder.class);
        RoleEntity adminRole = mock(RoleEntity.class);
        UserEntity existingAdmin = new UserEntity(
                "admin@vestia.local",
                "old-hash",
                Set.of(adminRole));
        given(adminRole.getId()).willReturn(1);
        given(roleRepository.findAllByNameIgnoreCase("ADMIN")).willReturn(List.of(adminRole));
        given(userRepository.findByEmailIgnoreCase("admin@vestia.local"))
                .willReturn(Optional.of(existingAdmin));

        AdminAccountBootstrap bootstrap = new AdminAccountBootstrap(
                roleRepository,
                userRepository,
                passwordEncoder,
                "admin@vestia.local",
                "new-password",
                false);
        bootstrap.run(mock(ApplicationArguments.class));

        assertEquals("old-hash", existingAdmin.getPasswordHash());
    }
}
