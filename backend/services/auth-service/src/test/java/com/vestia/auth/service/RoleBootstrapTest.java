package com.vestia.auth.service;

import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;

import com.vestia.auth.entity.RoleEntity;
import com.vestia.auth.repository.RoleRepository;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.boot.ApplicationArguments;

class RoleBootstrapTest {

    @Test
    void createsOnlyMissingRolesAndIncludesCustomer() {
        RoleRepository roleRepository = mock(RoleRepository.class);
        RoleEntity adminRole = new RoleEntity("ADMIN", "Administrator");
        given(roleRepository.findAllByNameIgnoreCase(anyString())).willAnswer(invocation ->
                invocation.getArgument(0, String.class).equalsIgnoreCase("ADMIN")
                        ? List.of(adminRole)
                        : List.of());
        ArgumentCaptor<RoleEntity> savedRoles = ArgumentCaptor.forClass(RoleEntity.class);

        new RoleBootstrap(roleRepository).run(mock(ApplicationArguments.class));

        verify(roleRepository, times(5)).save(savedRoles.capture());
        assertTrue(savedRoles.getAllValues().stream()
                .anyMatch(role -> role.getName().equals("CUSTOMER")));
        assertTrue(savedRoles.getAllValues().stream()
                .noneMatch(role -> role.getName().equals("ADMIN")));
    }
}
